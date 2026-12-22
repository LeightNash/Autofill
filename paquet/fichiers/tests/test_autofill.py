"""Tests automatiques des réglages. Aucun n'enregistre le son ou l'écran.

Lancer, depuis le dossier du projet :
    .venv\\Scripts\\python.exe -m unittest discover tests -v
"""

import gc
import os
import sys
import tempfile
import unittest
import wave
from array import array
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parent.parent))

from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QRadioButton

import app
import capture_audio
import ecran
import fenetre_fichier
import fenetre_reglages
import langue
import montage
import reglages
from fenetre_reglages import FenetreReglages
from reglages import Reglages

application = QApplication.instance() or QApplication([])
app.appliquer_theme(application)
ECRAN = ecran.Ecran(1, r"\\.\DISPLAY1", 0, 0, 1920, 1080, True)


class Base(unittest.TestCase):
    """Chaque test utilise son propre reglages.ini, jamais celui de l'application."""

    def setUp(self):
        temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(temporaire.cleanup)
        self.racine = Path(temporaire.name)
        self.ini = self.racine / "reglages.ini"
        self.defaut = self.racine / "Enregistrements"
        for cible, nom, valeur in (
            (reglages, "REGLAGES", self.ini),
            (reglages, "DOSSIER_PAR_DEFAUT", self.defaut),
            (fenetre_reglages, "DOSSIER_PAR_DEFAUT", self.defaut),
            # La transcription est une option : les tests passent avec ou sans elle.
            (app, "transcription_installee", lambda: True),
        ):
            remplace = mock.patch.object(cible, nom, valeur)
            remplace.start()
            self.addCleanup(remplace.stop)
        self.addCleanup(langue.changer_langue, "fr")
        # Exécuté juste avant : sinon Python peut détruire une fenêtre de test pendant
        # que Qt lui annonce le changement de langue, ce qui plante. Dans l'application,
        # les fenêtres sont rattachées à la principale et ne risquent rien.
        self.addCleanup(gc.collect)


class TestFichier(Base):
    def test_defauts_sans_fichier(self):
        r = reglages.lire()
        self.assertEqual(r, Reglages())
        self.assertEqual((r.images_par_seconde, r.qualite), (30, "normal"))
        self.assertIs(r.souris, True)
        self.assertEqual(r.transcription, "demander")

    def test_aller_retour(self):
        dossier = self.racine / "Été #1, vidéos 100%"
        dossier.mkdir()
        voulu = Reglages(60, "haute", False, str(dossier), "toujours", "en", 5, False)
        reglages.ecrire(voulu)
        self.assertEqual(reglages.lire(), voulu)
        self.assertEqual(reglages.lire().dossier_enregistrements(), dossier)

    def test_relecture_depuis_le_disque(self):
        self.ini.write_text(
            "[General]\nlangue=fr\napercu=false\nimages_par_seconde=60\nqualite=leger\n"
            "souris=false\ntranscription=jamais\n"
        )
        attendu = Reglages(60, "leger", False, "", "jamais", "fr", 2, False)
        self.assertEqual(reglages.lire(), attendu)

    def test_ancien_fichier_et_langue_conservee(self):
        self.ini.write_text("[General]\nlangue=en\napercu=false\n")
        r = reglages.lire()
        self.assertEqual(r, Reglages(apercu=False))
        reglages.ecrire(r)
        self.assertIn("langue=en", self.ini.read_text())

    def test_valeurs_incorrectes(self):
        self.ini.write_text(
            "[General]\nimages_par_seconde=abc\nqualite=4k\nsouris=peut-etre\n"
            "transcription=\ntranscription_participants=99\ntranscription_langue=de\n"
        )
        self.assertEqual(reglages.lire(), Reglages())

    def test_dossier_disparu(self):
        r = Reglages(dossier=str(self.racine / "absent"))
        self.assertTrue(r.dossier_introuvable())
        self.assertEqual(r.dossier_enregistrements(), self.defaut)
        self.assertFalse(Reglages().dossier_introuvable())


class TestCommandes(unittest.TestCase):
    def recettes(self, *choix):
        with mock.patch.object(ecran, "numero_ddagrab", return_value=0):
            return ecran._recettes(ECRAN, *choix)

    def apres(self, commande, option):
        return commande[commande.index(option) + 1]

    def test_toutes_les_combinaisons(self):
        attendus = {
            "leger": ("32", "30", "8M", "16M"),
            "normal": ("28", "26", "12M", "24M"),
            "haute": ("23", "21", "20M", "40M"),
        }
        for images in (30, 60):
            for qualite, (cq, crf, debit, tampon) in attendus.items():
                for souris in (True, False):
                    with self.subTest(images=images, qualite=qualite, souris=souris):
                        carte, secours = self.recettes(images, qualite, souris)
                        _, ips, entree, _, sortie = carte
                        self.assertEqual(ips, images)
                        self.assertIn(f"framerate={images}:", entree[-1])
                        self.assertTrue(entree[-1].endswith(f"draw_mouse={int(souris)}"))
                        self.assertEqual(self.apres(sortie, "-cq"), cq)
                        self.assertEqual(self.apres(sortie, "-maxrate"), debit)
                        self.assertEqual(self.apres(sortie, "-bufsize"), tampon)
                        _, ips, entree, _, sortie = secours
                        self.assertEqual(ips, 30)  # limite voulue du secours
                        self.assertEqual(self.apres(entree, "-framerate"), "30")
                        self.assertEqual(self.apres(entree, "-draw_mouse"), str(int(souris)))
                        self.assertEqual(self.apres(sortie, "-crf"), crf)

    def test_commande_complete(self):
        for images in (30, 60):
            with (
                self.subTest(images=images),
                mock.patch.object(ecran, "numero_ddagrab", return_value=0),
                mock.patch.object(ecran, "trouver_ffmpeg", return_value="ffmpeg"),
                mock.patch.object(ecran.subprocess, "Popen") as popen,
                mock.patch.object(ecran.ctypes, "windll"),
            ):
                popen.return_value._handle = 0
                capture = ecran.CaptureEcran(Path("."), ECRAN, images, "normal", True)
                capture.demarrer(0.0)
                capture.erreurs.close()
                commande = popen.call_args.args[0]
                self.assertEqual(self.apres(commande, "-r"), str(images))
                self.assertEqual(self.apres(commande, "-g"), str(images * 2))


class TestMontage(Base):
    def test_noms_de_dossier_difficiles(self):
        """Le # de « #OH CLAUDE » faisait échouer tous les MP4."""
        for nom in ("#dossier", "l'été à 100% & co", "a b [1] #2"):
            with self.subTest(dossier=nom):
                dossier = self.racine / nom
                dossier.mkdir()
                for piste in ("pc.wav", "micro.wav"):
                    with wave.open(str(dossier / piste), "wb") as w:
                        w.setparams((1, 2, 48000, 0, "NONE", ""))
                        w.writeframes(bytes(2 * 48000 * 2))
                for n in (1, 2):
                    montage.lancer_ffmpeg(
                        ["-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:duration=1"]
                        + ["-pix_fmt", "yuv420p", dossier / f"video_{n}.mkv"]
                    )
                montage.creer_mp4(
                    [(dossier / f"video_{n}.mkv", n - 1.0, "essai") for n in (1, 2)],
                    dossier / "pc.wav",
                    dossier / "micro.wav",
                    dossier / "fini.mp4",
                    2.0,
                )
                self.assertEqual(montage._taille_video(dossier / "fini.mp4"), "320x240")


class TestSon(Base):
    def test_casque_71_enregistre_en_stereo(self):
        """Un casque 7.1 donnait un WAV de 4 Go en 1 h 30, ce qui arrêtait l'enregistrement."""
        for canaux in (1, 2, 4, 6, 8):
            with self.subTest(canaux=canaux):
                audio = mock.Mock()
                appareil = {"name": "x", "defaultSampleRate": 48000.0, "index": 0}
                appareil["maxInputChannels"] = canaux
                chemin = self.racine / f"{canaux}.wav"
                piste = capture_audio.Piste(audio, "pc", appareil, chemin)
                # Une seconde : 1000 à l'avant gauche, silence ailleurs.
                son = array("h", ([1000] + [0] * (canaux - 1)) * 48000).tobytes()
                piste.demarrer(0.0)
                piste.file.put((1.0, son))
                piste.arreter(1.5)
                with wave.open(str(chemin), "rb") as w:
                    self.assertEqual(w.getnchannels(), min(canaux, 2))
                    self.assertEqual(w.getnframes(), 72000)
                    premiers = array("h", w.readframes(1))
                self.assertEqual(list(premiers), [1000] if canaux == 1 else [1000, 0])


class TestOptions(Base):
    def test_sans_transcription_aucune_question(self):
        """Même réglé sur « Toujours », rien ne démarre si l'option n'est pas installée."""
        reglages.ecrire(Reglages(transcription="toujours"))
        with mock.patch.object(app, "transcription_installee", lambda: False):
            self.assertIs(app.Fenetre.demander_transcription(mock.Mock()), False)
        self.assertEqual(
            app.Fenetre.demander_transcription(mock.Mock()), ("fr", 2)
        )


class TestTranscrireFichier(Base):
    def son(self, nom, secondes=1):
        chemin = self.racine / nom
        with wave.open(str(chemin), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(44100)
            w.writeframes(bytes(4 * 44100 * secondes))
        return chemin

    def depose(self, *chemins):
        donnees = QMimeData()
        donnees.setUrls([QUrl.fromLocalFile(str(c)) for c in chemins])
        return fenetre_fichier.fichier_depose(donnees)

    def test_depot(self):
        a, b = self.son("Été #1 100%.wav"), self.son("b.wav")
        self.assertEqual(self.depose(a), a)
        self.assertIsNone(self.depose(a, b))
        self.assertIsNone(self.depose(self.racine))
        lien = QMimeData()
        lien.setUrls([QUrl("https://example.com/a.mp3")])
        self.assertIsNone(fenetre_fichier.fichier_depose(lien))

    def test_fenetre(self):
        fenetre = fenetre_fichier.FenetreFichier()
        self.assertFalse(fenetre.valider.isEnabled())
        fenetre.choisir(self.son("Annuler"))  # nom identique à un texte traduit
        self.assertTrue(fenetre.valider.isEnabled())
        langue.changer_langue("en")
        self.assertEqual(fenetre.depot.text().replace("\u200b", ""), "Annuler")

    def test_son_extrait(self):
        sortie = self.racine / "sortie.wav"
        duree = montage.extraire_son(self.son("Été #1 100%.wav", 2), sortie)
        self.assertAlmostEqual(duree, 2, delta=0.05)

    def test_fichiers_illisibles(self):
        texte = self.racine / "faux.mp3"
        texte.write_text("ceci n'est pas un son")
        muet = self.racine / "muet.mp4"
        montage.lancer_ffmpeg(
            ["-f", "lavfi", "-i", "color=s=64x64:d=1", "-c:v", "mpeg4", muet]
        )
        for chemin, message in (
            (texte, "n'a pas pu être lu"),
            (self.racine / "absent.mp3", "n'a pas pu être lu"),
            (muet, "pas de son"),
        ):
            with self.subTest(chemin=chemin.name):
                with self.assertRaisesRegex(montage.ErreurMontage, message):
                    montage.extraire_son(chemin, self.racine / "sortie.wav")

    def test_texte_jamais_ecrase(self):
        self.assertEqual(app.nom_libre(self.racine, "a").name, "a.txt")
        (self.racine / "a.txt").write_text("important")
        self.assertEqual(app.nom_libre(self.racine, "a").name, "a_2.txt")


class TestAjouterOption(Base):
    def ouvrir(self, reponse, tache=None):
        """Clique sur « Ajouter une option » ; renvoie (lancement, fenêtre fermée)."""
        principale = app.Fenetre()
        self.addCleanup(principale.deleteLater)
        principale.tache = tache

        def cliquer(fenetre):
            fenetre.images.boutons[60].setChecked(True)
            fenetre.ajouter.click()
            return fenetre.result()

        with (
            mock.patch.object(FenetreReglages, "exec", cliquer),
            mock.patch.object(app, "QMessageBox") as boite,
            mock.patch.object(app.os, "startfile") as lancer,
            mock.patch.object(principale, "close") as fermer,
        ):
            boite.question.return_value = getattr(boite, reponse)
            principale.ouvrir_fenetre_reglages()
        return lancer, fermer

    def test_oui(self):
        lancer, fermer = self.ouvrir("Yes")
        chemin = lancer.call_args.args[0]
        self.assertTrue(chemin.is_file())
        self.assertEqual(lancer.call_args.kwargs, {"arguments": "-Relancer"})
        fermer.assert_called_once()
        self.assertEqual(reglages.lire().images_par_seconde, 60)  # réglages gardés

    def test_non_ou_occupe(self):
        for reponse, tache in (("No", None), ("Yes", object())):
            with self.subTest(reponse=reponse):
                lancer, fermer = self.ouvrir(reponse, tache)
                lancer.assert_not_called()
                fermer.assert_not_called()


class TestFermeture(Base):
    def test_quitter_ne_lance_pas_la_suite(self):
        """Quitter pendant la création du MP3 lançait la transcription, puis plantait."""
        for quitter, attendu in ((False, ["fini"]), (True, [])):
            with self.subTest(quitter=quitter):
                recus = []
                tache = app.Tache(
                    lambda t: t.requestInterruption() if quitter else None, None
                )
                tache.reussie.connect(lambda _: recus.append("fini"))
                tache.start()
                tache.wait()
                application.processEvents()
                self.assertEqual(recus, attendu)


class TestFenetres(Base):
    def test_champs_et_annulation(self):
        voulu = Reglages(60, "leger", False, "", "toujours", "en", 4, False)
        fenetre = FenetreReglages(voulu)
        self.assertEqual(fenetre.reglages(), voulu)
        self.assertEqual(fenetre.chemin.text(), str(self.defaut))

    def test_lignes_de_toujours(self):
        fenetre = FenetreReglages(Reglages())
        self.assertTrue(fenetre.participants.isHidden())
        fenetre.transcription.boutons["toujours"].setChecked(True)
        self.assertFalse(fenetre.participants.isHidden())
        fenetre.transcription.boutons["jamais"].setChecked(True)
        self.assertTrue(fenetre.langue.isHidden())

    def test_changer_de_dossier(self):
        fenetre = FenetreReglages(Reglages())
        for choisi, note in (
            (str(self.racine), str(self.racine)),
            ("", str(self.racine)),  # boîte annulée : rien ne change
            (str(self.defaut), ""),
        ):
            with mock.patch("fenetre_reglages.QFileDialog") as boite:
                boite.getExistingDirectory.return_value = choisi
                fenetre.changer.click()
            self.assertEqual(fenetre.reglages().dossier, note)

    def test_dossier_debranche_reste_memorise(self):
        absent = str(self.racine / "cle_usb")
        fenetre = FenetreReglages(Reglages(dossier=absent))
        self.assertEqual(fenetre.chemin.text(), str(self.defaut))
        self.assertEqual(fenetre.reglages().dossier, absent)

    def test_fenetre_principale(self):
        self.ini.write_text("[General]\nlangue=fr\napercu=false\n")
        principale = app.Fenetre()
        self.addCleanup(principale.deleteLater)
        self.assertTrue(principale.bouton_reglages.isEnabled())

        def valider(fenetre):
            fenetre.apercu.boutons[True].setChecked(True)
            fenetre.images.boutons[60].setChecked(True)
            return 1

        with mock.patch.object(FenetreReglages, "exec", valider):
            principale.bouton_reglages.click()
        self.assertEqual(reglages.lire(), Reglages(images_par_seconde=60))
        with mock.patch.object(FenetreReglages, "exec", lambda f: 0):
            principale.bouton_reglages.click()
        self.assertEqual(reglages.lire(), Reglages(images_par_seconde=60))
        # Une capture suit le réglage, sans relancer l'application.
        capture = principale.capture
        capture.date = None
        with (
            mock.patch.object(capture, "_ouvrir_apercu") as apercu,
            mock.patch("capture_ecran.enregistrer_sur_bureau") as bureau,
        ):
            bureau.return_value = Path("essai.png")
            capture._traiter("image")
            apercu.assert_called_once()
            bureau.assert_not_called()
            reglages.ecrire(Reglages(apercu=False))
            capture._traiter("image")
            apercu.assert_called_once()
            bureau.assert_called_once()

        principale.enregistreur = object()
        principale.actualiser_boutons()
        self.assertFalse(principale.bouton_reglages.isEnabled())
        principale.enregistreur = None
        principale.actualiser_boutons()
        self.assertTrue(principale.bouton_reglages.isEnabled())

    def test_bouton_ouvrir_le_dossier(self):
        principale = app.Fenetre()
        self.addCleanup(principale.deleteLater)
        choisi = self.racine / "choisi"
        choisi.mkdir()
        reglages.ecrire(Reglages(dossier=str(choisi)))
        with mock.patch.object(app.os, "startfile") as ouvrir:
            principale.bouton_dossier.click()
            ouvrir.assert_called_with(choisi)
            choisi.rmdir()
            principale.bouton_dossier.click()
            ouvrir.assert_called_with(self.defaut)
        self.assertTrue(self.defaut.is_dir())

    def test_demander_toujours_jamais(self):
        principale = app.Fenetre()
        self.addCleanup(principale.deleteLater)
        with mock.patch.object(app.FenetreQuestions, "exec", return_value=0) as question:
            reglages.ecrire(Reglages(transcription="jamais"))
            self.assertIs(principale.demander_transcription(), False)
            reglages.ecrire(Reglages(transcription="toujours", transcription_langue="en"))
            self.assertEqual(principale.demander_transcription(), ("en", 2))
            question.assert_not_called()
            reglages.ecrire(Reglages())
            self.assertIs(principale.demander_transcription(), False)
            question.assert_called_once()
            question.return_value = 1
            self.assertEqual(principale.demander_transcription(), ("fr", 2))

    def test_deux_langues(self):
        fenetre = FenetreReglages(Reglages())
        textes = [
            o
            for genre in (QLabel, QPushButton, QRadioButton)
            for o in fenetre.findChildren(genre)
            if o.property("fr_setText")
        ]
        self.assertGreater(len(textes), 20)
        for objet in textes:
            francais = objet.property("fr_setText")
            self.assertEqual(objet.text(), francais)
            if not francais.isdecimal():
                self.assertIn(francais, langue.ANGLAIS)
        langue.changer_langue("en")
        self.assertEqual(fenetre.windowTitle(), "Settings")
        self.assertEqual(fenetre.changer.text(), "Change...")
        self.assertEqual(
            langue.tr(
                "Enregistrement du son en cours\nLe dossier choisi est introuvable, "
                "j'enregistre dans le dossier habituel."
            ),
            "Recording sound\nThe chosen folder was not found, saving to the usual folder.",
        )


if __name__ == "__main__":
    unittest.main()
