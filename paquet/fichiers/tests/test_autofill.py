"""Tests automatiques des réglages. Aucun n'enregistre le son ou l'écran.

Lancer, depuis le dossier du projet :
    .venv\\Scripts\\python.exe -m unittest discover tests -v
"""

import gc
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave
import weakref
from array import array
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parent.parent))

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QRadioButton

import apercu
import app
import capture_audio
import capture_ecran
import composants
import ecran
import fenetre_fichier
import fenetre_reglages
import langue
import montage
import reglages
import theme_cyber
from fenetre_reglages import PageReglages
from reglages import Reglages

application = QApplication.instance() or QApplication([])
app.appliquer_theme(application)
ECRAN = ecran.Ecran(1, r"\\.\DISPLAY1", 0, 0, 1920, 1080, True)


def detruire_les_fenetres():
    """Ferme et détruit vraiment les fenêtres d'un test, sinon chaque changement de thème
    les restyle toutes et la suite devient très lente."""
    for fenetre in application.topLevelWidgets():
        if isinstance(fenetre, app.Fenetre):
            if fenetre.tache is not None and isinstance(fenetre.tache, app.Tache):
                fenetre.tache.wait()
            fenetre.lecture.wait()
            fenetre.enregistreur = fenetre.tache = None
        fenetre.close()
        fenetre.deleteLater()
    application.sendPostedEvents(None, QEvent.DeferredDelete)
    application.processEvents()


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
        self.addCleanup(detruire_les_fenetres)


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

    def test_ecran(self):
        page = fenetre_fichier.PageFichier()
        self.assertFalse(page.principal.isEnabled())
        fichier = self.son("Annuler")  # nom identique à un texte traduit
        page.choisir(fichier)
        self.assertTrue(page.principal.isEnabled())
        self.assertEqual(page.nom.toolTip(), str(fichier))
        langue.changer_langue("en")
        self.assertEqual(page.nom.text().replace("\u200b", ""), "Annuler")
        self.assertEqual(page.principal.text(), "Transcribe the file")
        self.assertEqual((page.personnes.minimum(), page.personnes.maximum()), (1, 20))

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


class TestOuvertureRapide(Base):
    """La fenêtre s'affiche d'abord, les périphériques se lisent ensuite."""

    NOMS = {"pc": "Casque [Loopback]", "micro": "Micro USB"}

    def ouvrir(self, noms_par_defaut):
        remplace = mock.patch.object(app, "noms_par_defaut", noms_par_defaut)
        remplace.start()
        self.addCleanup(remplace.stop)
        principale = app.Fenetre()
        principale.show()
        return principale

    def attendre(self, condition):
        limite = time.perf_counter() + 5
        while not condition() and time.perf_counter() < limite:
            application.processEvents()
            time.sleep(0.005)
        self.assertTrue(condition())

    def textes(self, principale):
        return [etiquette.text() for etiquette in principale.appareils]

    def test_rien_de_lourd_a_l_ouverture(self):
        code = (
            "import sys, app; "
            "print([m for m in ('numpy', 'pyaudiowpatch', 'mss') if m in sys.modules])"
        )
        resultat = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=Path(app.__file__).parent,
            capture_output=True,
            text=True,
        )
        self.assertEqual(resultat.stdout.strip(), "[]", resultat.stderr)

    def test_lecture_sans_bloquer(self):
        suite = threading.Event()
        self.addCleanup(suite.set)
        fils = []

        def lente():
            fils.append(threading.current_thread())
            suite.wait(5)
            return self.NOMS

        principale = self.ouvrir(lente)
        self.attendre(lambda: fils)
        self.assertIsNot(fils[0], threading.main_thread())
        self.assertEqual(self.textes(principale), ["Recherche du périphérique"] * 2)
        principale.suivre_appareils()  # la veille ne lance pas une deuxième lecture
        self.assertEqual(len(fils), 1)
        suite.set()
        self.attendre(lambda: self.textes(principale) == ["Casque", "Micro USB"])

    def test_changement_de_casque(self):
        noms = dict(self.NOMS)
        principale = self.ouvrir(lambda: dict(noms))
        self.attendre(lambda: self.textes(principale) == ["Casque", "Micro USB"])
        self.attendre(lambda: not principale.lecture.isRunning())
        noms.update(pc="Enceintes [Loopback]", micro=None)
        principale.suivre_appareils()
        self.attendre(
            lambda: self.textes(principale) == ["Enceintes", "Aucun périphérique trouvé"]
        )

    def test_enregistrer_des_l_ouverture(self):
        """L'enregistreur attend la fin de la lecture, et garde ses propres noms."""
        etapes = []

        def lente():
            etapes.append("lecture")
            time.sleep(0.3)
            etapes.append("lue")
            return self.NOMS

        pistes = [mock.Mock(appareil="Casque choisi"), mock.Mock(appareil="Micro choisi")]

        def enregistreur(*_):
            etapes.append("enregistreur")
            return mock.Mock(pistes=pistes)

        principale = self.ouvrir(lente)
        self.attendre(lambda: etapes)
        with (
            mock.patch.object(app, "Enregistreur", enregistreur),
            mock.patch.object(principale, "rafraichir"),
        ):
            principale.demarrer()
            self.assertEqual(etapes, ["lecture", "lue", "enregistreur"])
            for _ in range(20):
                application.processEvents()
            principale.suivre_appareils()  # pas de lecture pendant l'enregistrement
            self.assertFalse(principale.lecture.isRunning())
            self.assertEqual(self.textes(principale), ["Casque choisi", "Micro choisi"])
            principale.horloge.stop()
            principale.enregistreur = None

    def test_fermer_pendant_la_lecture(self):
        etapes = []

        def lente():
            etapes.append("lecture")
            time.sleep(0.3)
            etapes.append("lue")
            return self.NOMS

        principale = self.ouvrir(lente)
        self.attendre(lambda: etapes)
        self.assertTrue(principale.close())
        self.assertEqual(etapes, ["lecture", "lue"])
        self.assertFalse(principale.lecture.isRunning())
        self.assertFalse(principale.veille.isActive())


class TestAjouterOption(Base):
    def ouvrir(self, reponse, tache=None):
        """Clique sur « Ajouter une option » ; renvoie (fenêtre, lancement, fermeture)."""
        principale = app.Fenetre()
        principale.ouvrir_reglages()
        page = principale.pages.currentWidget()
        page.images.boutons[60].setChecked(True)
        principale.tache = tache
        with (
            mock.patch.object(app, "QMessageBox") as boite,
            mock.patch.object(app.os, "startfile") as lancer,
            mock.patch.object(principale, "close") as fermer,
        ):
            boite.question.return_value = getattr(boite, reponse)
            page.ajouter.click()
        return principale, lancer, fermer

    def test_oui(self):
        _, lancer, fermer = self.ouvrir("Yes")
        chemin = lancer.call_args.args[0]
        self.assertTrue(chemin.is_file())
        self.assertEqual(lancer.call_args.kwargs, {"arguments": "-Relancer"})
        fermer.assert_called_once()
        self.assertEqual(reglages.lire().images_par_seconde, 60)  # réglages gardés

    def test_non_ou_occupe(self):
        for reponse, tache in (("No", None), ("Yes", object())):
            with self.subTest(reponse=reponse):
                principale, lancer, fermer = self.ouvrir(reponse, tache)
                lancer.assert_not_called()
                fermer.assert_not_called()
                if tache is not None:  # refus écrit sur place
                    page = principale.pages.currentWidget()
                    self.assertEqual(page.alertes[1].text(), app.OCCUPE)
                # On reste sur les réglages, et rien n'est écrit.
                self.assertIsNot(principale.pages.currentWidget(), principale.accueil)
                self.assertFalse(self.ini.exists())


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
        fenetre = PageReglages(voulu)
        self.assertEqual(fenetre.reglages(), voulu)
        self.assertEqual(fenetre.chemin, self.defaut)
        self.assertEqual(fenetre.nom_dossier.toolTip(), str(self.defaut))

    def test_lignes_de_toujours(self):
        fenetre = PageReglages(Reglages())
        self.assertFalse(fenetre.participants.isVisibleTo(fenetre))
        fenetre.transcription.boutons["toujours"].setChecked(True)
        self.assertTrue(fenetre.participants.isVisibleTo(fenetre))
        fenetre.transcription.boutons["jamais"].setChecked(True)
        self.assertFalse(fenetre.langue.isVisibleTo(fenetre))

    def test_changer_de_dossier(self):
        fenetre = PageReglages(Reglages())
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
        fenetre = PageReglages(Reglages(dossier=absent))
        self.assertEqual(fenetre.chemin, self.defaut)
        self.assertEqual(fenetre.reglages().dossier, absent)

    def test_fenetre_principale(self):
        self.ini.write_text("[General]\nlangue=fr\napercu=false\n")
        principale = app.Fenetre()
        self.assertTrue(principale.bouton_reglages.isEnabled())

        principale.bouton_reglages.click()
        page = principale.pages.currentWidget()
        page.apercu.setChecked(True)
        page.images.boutons[60].setChecked(True)
        page.enregistrer.click()
        self.assertIs(principale.pages.currentWidget(), principale.accueil)
        self.assertEqual(reglages.lire(), Reglages(images_par_seconde=60))
        principale.bouton_reglages.click()
        page = principale.pages.currentWidget()
        page.images.boutons[30].setChecked(True)
        page.annuler.click()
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
        reglages.ecrire(Reglages(transcription="jamais"))
        self.assertIs(principale.demander_transcription(), False)
        reglages.ecrire(Reglages(transcription="toujours", transcription_langue="en"))
        self.assertEqual(principale.demander_transcription(), ("en", 2))
        reglages.ecrire(Reglages())
        self.assertIsNone(principale.demander_transcription())  # il faut demander

    def test_deux_langues(self):
        fenetre = PageReglages(Reglages())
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
            if not francais.isdecimal() and not francais.startswith("Thème "):
                self.assertIn(francais, langue.ANGLAIS)
        langue.changer_langue("en")
        self.assertEqual(fenetre.enregistrer.text(), "Save settings")
        self.assertEqual(fenetre.changer.text(), "Change folder")
        self.assertEqual(
            [b.text() for b in fenetre.theme.boutons.values()], ["Theme 1", "Theme 2"]
        )
        self.assertEqual(
            langue.tr(
                "Une erreur est survenue\nLe dossier choisi est introuvable, "
                "j'enregistre dans le dossier habituel."
            ),
            "An error occurred\nThe chosen folder was not found, saving to the usual folder.",
        )


class TestInterface(Base):
    """La nouvelle fenêtre principale, dans les deux thèmes."""

    def setUp(self):
        super().setUp()
        self.addCleanup(self.theme, theme_cyber.STYLE_ACTIF)

    def theme(self, style):
        theme_cyber.STYLE_ACTIF = style
        application.setStyleSheet("")
        app.appliquer_theme(application)

    def fenetres(self):
        """Une fenêtre principale par thème."""
        for style in ("cyber", "classique"):
            self.theme(style)
            principale = app.Fenetre()
            principale.affichee = True  # ne lit pas les vrais périphériques
            principale.show()
            application.processEvents()
            yield principale

    def place(self, principale, widget):
        principale.accueil.layout().activate()
        application.processEvents()
        return widget.rect().translated(widget.mapTo(principale, widget.rect().topLeft()))

    def test_logo_sans_phrase_et_rien_au_repos(self):
        for principale in self.fenetres():
            textes = [o.text() for o in principale.findChildren(QLabel)]
            self.assertFalse([t for t in textes if "enregistre_transcrit" in t])
            self.assertEqual(principale.etat.text(), "")
            self.assertEqual(principale.capture.message.text(), "")
            self.assertEqual(principale.capture.bouton_texte.text(), "Copier le texte d'une zone")
            self.assertEqual(principale.bouton_reglages.text(), "")
            self.assertFalse(principale.bouton_reglages.icon().isNull())
            self.assertFalse(principale.bouton_arreter.isVisible())

    def test_les_messages_ne_font_rien_sauter(self):
        for principale in self.fenetres():
            capture = principale.capture
            suivis = (
                principale.duree,
                principale.commandes,
                principale.bouton_fichier,
                capture.bouton_zone,
                capture.bouton_texte,
            )
            avant = [self.place(principale, w) for w in suivis], principale.height()
            for message in (
                "Transcription en cours...",
                "Enregistrement et transcription terminés\n2026-01-01_12h00",
            ):
                principale.dire(message)
                poser_message = "Texte copié (12 mots). Colle-le avec Ctrl+V.\nDeux"
                langue.poser(capture.message, poser_message)
                apres = [self.place(principale, w) for w in suivis], principale.height()
                self.assertEqual(apres, avant)
            principale.dire("Transcription en cours...")
            principale.avancement.show()
            self.assertEqual(
                ([self.place(principale, w) for w in suivis], principale.height()), avant
            )
            principale.avancement.hide()
            principale.dire("")
            principale.afficher_alerte("Erreur sur\ndeux lignes")
            self.assertEqual(
                ([self.place(principale, w) for w in suivis], principale.height()), avant
            )

    def test_un_long_message_ne_tasse_rien(self):
        long = "La carte graphique n'est pas utilisable, ce sera plus lent. " * 3
        for principale in self.fenetres():
            suivis = (principale.duree, principale.commandes, principale.bouton_fichier)
            with mock.patch.object(principale, "hauteur_max", lambda: 2000):
                avant = [self.place(principale, w) for w in suivis]
                hauteur = principale.height()
                principale.afficher_alerte(long)
                application.processEvents()
                self.assertGreater(principale.height(), hauteur)
                self.assertEqual([self.place(principale, w) for w in suivis], avant)
                principale.afficher_alerte("")
                application.processEvents()
                self.assertEqual(principale.height(), hauteur)
                self.assertEqual([self.place(principale, w) for w in suivis], avant)

    def test_arreter_prend_la_place_des_deux_boutons(self):
        for principale in self.fenetres():
            audio = self.place(principale, principale.bouton_audio)
            video = self.place(principale, principale.bouton_video)
            principale.enregistreur = object()
            principale.actualiser_boutons()
            self.assertEqual(
                self.place(principale, principale.bouton_arreter), audio.united(video)
            )
            self.assertTrue(principale.bouton_arreter.isVisible())
            self.assertFalse(principale.bouton_audio.isVisible())
            self.assertEqual(principale.titre_enregistrement.text(), "Enregistrement en cours")
            principale.enregistreur = None
            principale.actualiser_boutons()
            self.assertEqual(self.place(principale, principale.bouton_audio), audio)
            self.assertFalse(principale.bouton_arreter.isVisible())

    def test_interrupteur_au_clavier(self):
        for principale in self.fenetres():
            bouton = principale.boutons_source[1]
            self.assertIsInstance(bouton, composants.Interrupteur)
            self.assertEqual(bouton.accessibleName(), "Micro")
            self.assertTrue(bouton.focusPolicy() & Qt.TabFocus)
            principale.enregistreur = mock.Mock(pistes=[mock.Mock(), mock.Mock()])
            QTest.keyClick(bouton, Qt.Key_Space)
            self.assertFalse(bouton.isChecked())
            self.assertIs(principale.enregistreur.pistes[1].coupe, True)
            QTest.keyClick(bouton, Qt.Key_Space)
            self.assertIs(principale.enregistreur.pistes[1].coupe, False)
            principale.enregistreur = None
            langue.changer_langue("en")
            self.assertEqual(bouton.accessibleName(), "Microphone")
            self.assertEqual(principale.capture.bouton_texte.text(), "Copy text from an area")
            langue.changer_langue("fr")

    def test_reglages_interrupteurs_et_choix_colles(self):
        fenetre = PageReglages(Reglages(souris=False))
        self.assertIsInstance(fenetre.souris, composants.Interrupteur)
        self.assertIsInstance(fenetre.qualite, composants.ChoixColle)
        self.assertFalse(fenetre.reglages().souris)
        QTest.keyClick(fenetre.souris, Qt.Key_Space)
        QTest.keyClick(fenetre.qualite.boutons["haute"], Qt.Key_Space)
        self.assertEqual(
            (fenetre.reglages().souris, fenetre.reglages().qualite), (True, "haute")
        )
        self.assertEqual(sum(b.isChecked() for b in fenetre.qualite.boutons.values()), 1)
        self.assertEqual(fenetre.qualite.accessibleName(), "Qualité vidéo")


class Deux(TestInterface):
    """Aide commune aux tests des écrans, sans relancer ceux de TestInterface."""


for _nom in [n for n in vars(TestInterface) if n.startswith("test_")]:
    setattr(Deux, _nom, None)


class TestEcranReglages(Deux):
    def ouvrir(self, principale):
        principale.bouton_reglages.click()
        application.processEvents()
        return principale.pages.currentWidget()

    def test_theme_par_defaut_et_ancien_choix(self):
        self.assertEqual(reglages.lire().theme, "moderne")
        self.ini.write_text("[General]\ntheme=webcore\n")
        self.assertEqual(reglages.lire().theme, "webcore")
        page = PageReglages(reglages.lire())
        self.assertEqual(
            {c: b.text() for c, b in page.theme.boutons.items()},
            {"moderne": "Thème 1", "webcore": "Thème 2"},
        )

    def test_un_troisieme_theme_suffit_dans_la_liste(self):
        with mock.patch.dict(reglages.THEMES, {"essai": "classique"}):
            page = PageReglages(Reglages())
            self.assertEqual(page.theme.boutons["essai"].text(), "Thème 3")
            langue.changer_langue("en")
            self.assertEqual(page.theme.boutons["essai"].text(), "Theme 3")

    def test_rien_n_est_ecrit_avant_enregistrer(self):
        for principale in self.fenetres():
            for quitter in ("bouton", "echap"):
                page = self.ouvrir(principale)
                self.assertTrue(page.isVisible())
                self.assertFalse(principale.bouton_audio.isVisible())
                QTest.keyClick(page.qualite.boutons["haute"], Qt.Key_Space)
                if quitter == "bouton":
                    page.annuler.click()
                else:
                    QTest.keyClick(page.qualite.boutons["haute"], Qt.Key_Escape)
                self.assertFalse(self.ini.exists())
                self.assertIs(principale.pages.currentWidget(), principale.accueil)
                self.assertTrue(principale.bouton_audio.isVisible())

    def test_entree_enregistre_sauf_sur_annuler(self):
        for principale in self.fenetres():
            reglages.ecrire(Reglages())
            page = self.ouvrir(principale)
            page.images.boutons[60].setChecked(True)
            with mock.patch.object(principale, "focusWidget", lambda: page.annuler):
                QTest.keyClick(principale, Qt.Key_Return)
            self.assertEqual(reglages.lire().images_par_seconde, 30)
            page = self.ouvrir(principale)
            page.images.boutons[60].setChecked(True)
            QTest.keyClick(page.participants, Qt.Key_Return)
            self.assertEqual(reglages.lire().images_par_seconde, 60)
            self.assertIs(principale.pages.currentWidget(), principale.accueil)

    def test_grises_pendant_un_appel_et_la_question_seulement(self):
        for principale in self.fenetres():
            principale.enregistreur = object()
            principale.actualiser_boutons()
            self.assertFalse(principale.bouton_reglages.isEnabled())
            principale.ouvrir_reglages()
            self.assertIs(principale.pages.currentWidget(), principale.accueil)
            principale.enregistreur = None
            principale.montrer_question(True)
            self.assertFalse(principale.bouton_reglages.isEnabled())
            principale.ouvrir_reglages()
            self.assertIs(principale.pages.currentWidget(), principale.accueil)
            principale.montrer_question(False)
            principale.tache = object()  # création d'un fichier ou transcription
            principale.actualiser_boutons()
            self.assertTrue(principale.bouton_reglages.isEnabled())
            self.assertFalse(principale.bouton_audio.isEnabled())
            self.ouvrir(principale)
            self.assertIsNot(principale.pages.currentWidget(), principale.accueil)

    def test_rien_de_perdu_pendant_un_travail(self):
        for principale in self.fenetres():
            principale.dossier = self.racine / "2026-01-01_12h00"
            principale.tache = object()
            principale.dire("Transcription en cours")
            principale.afficher_alerte("Arrêt inattendu.")
            page = self.ouvrir(principale)
            self.assertEqual(page.etat.text(), "Transcription en cours")
            self.assertTrue(page.alertes[0].isVisible())
            page.images.boutons[60].setChecked(True)
            principale.terminer("Enregistrement et transcription terminés")
            # La fin s'affiche sur les réglages, sans les fermer ni perdre le choix.
            self.assertIs(principale.pages.currentWidget(), page)
            self.assertIn("terminés", page.etat.text())
            self.assertTrue(page.images.boutons[60].isChecked())
            page.enregistrer.click()
            self.assertIn("terminés", principale.etat.text())
            self.assertTrue(principale.alerte.isVisible())

    def test_theme_change_pendant_un_travail(self):
        for principale in self.fenetres():
            principale.tache = object()
            principale.dire("Transcription en cours")
            page = self.ouvrir(principale)
            autre = "moderne" if theme_cyber.STYLE_ACTIF == "cyber" else "webcore"
            page.theme.boutons[autre].setChecked(True)
            page.enregistrer.click()
            self.assertEqual(principale.etat.text(), "Transcription en cours")
            self.assertFalse(principale.bouton_relancer.isVisible())
            reglages.ecrire(Reglages())

    def test_messages_au_repos_non_repetes(self):
        for principale in self.fenetres():
            principale.dire("Enregistrement sauvegardé")
            page = self.ouvrir(principale)
            self.assertFalse(page.messages.isVisible())

    def test_pas_de_fichier_depose_sur_les_reglages(self):
        for principale in self.fenetres():
            self.ouvrir(principale)
            evenement = mock.Mock()
            principale.dragEnterEvent(evenement)
            evenement.acceptProposedAction.assert_not_called()

    def test_petit_ecran(self):
        """Le contenu défile, les deux boutons restent visibles."""
        for principale in self.fenetres():
            reglages.ecrire(Reglages(transcription="toujours"))
            avant = principale.size()
            with mock.patch.object(principale, "hauteur_max", lambda: 560):
                page = self.ouvrir(principale)
                self.assertLessEqual(principale.height(), max(560, avant.height()))
                principale.resize(principale.width(), 560)
                application.processEvents()
                self.assertEqual(principale.height(), 560)
                self.assertGreater(page.defilement.verticalScrollBar().maximum(), 0)
                for bouton in (page.annuler, page.enregistrer):
                    bas = bouton.mapTo(principale, QPoint(0, bouton.height())).y()
                    self.assertLessEqual(bas, 560)
                page.annuler.click()
            application.processEvents()
            self.assertEqual(principale.size(), avant)

    def test_la_fenetre_ne_grandit_pas_sans_besoin(self):
        for principale in self.fenetres():
            reglages.ecrire(Reglages())
            avant = principale.size()
            page = self.ouvrir(principale)
            voulue = page.hauteur_voulue(principale.width())
            self.assertEqual(principale.width(), avant.width())
            self.assertLessEqual(principale.height(), max(avant.height(), voulue))
            page.annuler.click()
            application.processEvents()
            self.assertEqual(principale.size(), avant)

    def test_changement_de_theme_sur_place(self):
        for principale in self.fenetres():
            autre = "moderne" if theme_cyber.STYLE_ACTIF == "cyber" else "webcore"
            actif = "webcore" if autre == "moderne" else "moderne"
            reglages.ecrire(Reglages(theme=actif))
            principale.dire("Enregistrement sauvegardé\n2026-01-01_12h00")
            application.processEvents()
            avant = principale.size()
            page = self.ouvrir(principale)
            self.assertFalse(page.note_theme.isVisible())
            page.theme.boutons[autre].setChecked(True)
            self.assertTrue(page.note_theme.isVisible())
            with mock.patch.object(app, "QMessageBox") as boite:
                page.enregistrer.click()
            application.processEvents()
            self.assertEqual(boite.method_calls, [])
            self.assertTrue(principale.bouton_relancer.isVisible())
            self.assertEqual(principale.size(), avant)
            with (
                mock.patch.object(app.QProcess, "startDetached") as lancer,
                mock.patch.object(principale, "close") as fermer,
            ):
                principale.bouton_relancer.click()
            lancer.assert_called_once()
            fermer.assert_called_once()
            # Revenir au thème affiché : plus rien à relancer.
            page = self.ouvrir(principale)
            page.theme.boutons[actif].setChecked(True)
            page.enregistrer.click()
            self.assertFalse(principale.bouton_relancer.isVisible())


class TestQuestion(Deux):
    """La question s'affiche pendant que le fichier se crée. Faux son, fausses images."""

    def arreter(self, principale, video=False, echec=False, mp4_rate=False):
        """Arrête un faux enregistrement ; le fichier se crée quand on libère `suite`."""
        dossier = self.racine / f"call_{id(principale)}_{time.perf_counter_ns()}"
        dossier.mkdir()
        principale.dossier = dossier
        principale.son_pc, principale.micro = dossier / "son_du_pc.wav", dossier / "micro.wav"
        for piste in (principale.son_pc, principale.micro):
            piste.write_bytes(b"son")
        suite = threading.Event()
        self.addCleanup(suite.set)

        def mp3(son_pc, micro, sortie):
            suite.wait(5)
            if echec:
                raise montage.ErreurMontage("FFmpeg a échoué : essai")
            sortie.write_bytes(b"mp3")

        def mp4(morceaux, son_pc, micro, sortie, duree):
            suite.wait(5)
            if mp4_rate:
                raise montage.ErreurMontage("essai")
            sortie.write_bytes(b"mp4")

        for nom, faux in (("creer_mp3", mp3), ("creer_mp4", mp4)):
            remplace = mock.patch.object(app, nom, faux)
            remplace.start()
            self.addCleanup(remplace.stop)
        principale.enregistreur = mock.Mock(duree=12.0)
        if video:
            principale.ecran = mock.Mock()
            principale.ecran.arreter.return_value = []
        principale.arreter()
        application.processEvents()
        return suite

    def creer(self, principale, suite):
        """Laisse le fichier se créer et la fenêtre recevoir le résultat."""
        suite.set()
        tache = principale.tache
        if tache is not None:
            tache.wait()
        application.processEvents()

    def en_question(self, principale):
        return principale.milieu.currentWidget() is principale.question

    def test_la_question_n_agrandit_pas_la_fenetre(self):
        for principale in self.fenetres():
            sources = principale.milieu.widget(0).sizeHint().height()
            self.assertLessEqual(principale.question.sizeHint().height(), sources)

    def test_ce_qui_s_affiche(self):
        for principale in self.fenetres():
            avant = principale.size()
            zone = self.place(principale, principale.capture.bouton_zone)
            suite = self.arreter(principale)
            self.assertTrue(self.en_question(principale))
            self.assertIsNone(QApplication.activeModalWidget())
            self.assertEqual(
                principale.titre_enregistrement.text(), "Transcrire cet enregistrement ?"
            )
            self.assertEqual(principale.question.non.text(), "Garder seulement le MP3")
            self.assertFalse(principale.bouton_fichier.isEnabled())
            self.assertFalse(principale.bouton_reglages.isEnabled())
            self.assertTrue(principale.bouton_dossier.isEnabled())
            self.assertTrue(principale.capture.bouton_zone.isEnabled())
            self.assertFalse(principale.bouton_audio.isVisible())
            # Rien ne saute sous la question.
            self.assertEqual(principale.size(), avant)
            self.assertEqual(self.place(principale, principale.capture.bouton_zone), zone)
            langue.changer_langue("en")
            self.assertEqual(principale.question.oui.text(), "Transcribe the recording")
            self.assertEqual(principale.question.non.text(), "Keep only the MP3")
            langue.changer_langue("fr")
            self.creer(principale, suite)
            principale.question.non.click()

    def test_fichier_fini_avant_ou_apres_la_reponse(self):
        for principale in self.fenetres():
            for fini_avant in (True, False):
                for transcrire in (True, False):
                    with self.subTest(fini_avant=fini_avant, transcrire=transcrire):
                        with mock.patch.object(principale, "transcrire") as appel:
                            suite = self.arreter(principale)
                            bouton = principale.question.oui
                            if not transcrire:
                                bouton = principale.question.non
                            if fini_avant:
                                self.creer(principale, suite)
                                self.assertTrue(self.en_question(principale))
                                appel.assert_not_called()
                                self.assertTrue(principale.micro.exists())
                                bouton.click()
                                bouton.click()  # un double clic ne compte qu'une fois
                            else:
                                bouton.click()
                                bouton.click()
                                self.assertFalse(self.en_question(principale))
                                appel.assert_not_called()
                                self.assertTrue(principale.micro.exists())
                                self.creer(principale, suite)
                        self.assertTrue(
                            (principale.dossier / "enregistrement.mp3").exists()
                        )
                        if transcrire:
                            appel.assert_called_once_with("fr", 2)
                            self.assertTrue(principale.micro.exists())
                            principale.terminer("")
                        else:
                            appel.assert_not_called()
                            self.assertFalse(principale.micro.exists())
                        self.assertIsNone(principale.tache)

    def test_video(self):
        for principale in self.fenetres():
            suite = self.arreter(principale, video=True)
            self.assertEqual(principale.question.non.text(), "Garder seulement le MP4")
            self.creer(principale, suite)
            self.assertEqual(principale.question.non.text(), "Garder seulement le MP4")
            principale.question.non.click()
            suite = self.arreter(principale, video=True, mp4_rate=True)
            self.creer(principale, suite)
            self.assertEqual(principale.question.non.text(), "Garder seulement le MP3")
            principale.question.non.click()

    def test_clavier(self):
        for principale in self.fenetres():
            for touche, attendu in ((Qt.Key_Return, ("en", 3)), (Qt.Key_Escape, False)):
                with mock.patch.object(principale, "transcrire"):
                    self.arreter(principale)
                    question = principale.question
                    question.langue.boutons["en"].setChecked(True)
                    question.participants.setValue(3)
                    QTest.keyClick(question.participants, touche)
                    self.assertFalse(self.en_question(principale))
                    self.assertEqual(principale.reponse, attendu)
                    principale.tache = None

    def test_erreur_pendant_la_question(self):
        for principale in self.fenetres():
            suite = self.arreter(principale, echec=True)
            with mock.patch.object(principale, "transcrire") as appel:
                self.creer(principale, suite)
                self.assertFalse(self.en_question(principale))
                principale.question.oui.click()  # trop tard : sans effet
                appel.assert_not_called()
            self.assertTrue(principale.alerte.isVisible())
            self.assertTrue(principale.micro.exists())
            self.assertTrue(principale.son_pc.exists())
            self.assertTrue(principale.bouton_audio.isEnabled())

    def test_fermer_apres_le_fichier(self):
        for principale in self.fenetres():
            self.creer(principale, self.arreter(principale))
            with mock.patch.object(app, "QMessageBox") as boite:
                self.assertTrue(principale.close())
            self.assertEqual(boite.method_calls, [])
            for nom in ("son_du_pc.wav", "micro.wav", "enregistrement.mp3"):
                self.assertTrue((principale.dossier / nom).exists(), nom)

    def test_fermer_avant_le_fichier(self):
        for principale in self.fenetres():
            suite = self.arreter(principale)
            with mock.patch.object(app, "QMessageBox") as boite:
                self.assertFalse(principale.close())  # « non » : on reste
                self.assertTrue(self.en_question(principale))
                boite.question.return_value = boite.Yes
                threading.Timer(0.2, suite.set).start()
                self.assertTrue(principale.close())
            application.processEvents()
            for nom in ("son_du_pc.wav", "micro.wav", "enregistrement.mp3"):
                self.assertTrue((principale.dossier / nom).exists(), nom)

    def clic(self, principale, point):
        """Un vrai clic de souris sur la fenêtre, sur ce qui se trouve à cet endroit."""
        QTest.mouseClick(principale.windowHandle(), Qt.LeftButton, Qt.NoModifier, point)
        application.processEvents()

    def endroit(self, principale, bouton, hauteur=0.5):
        zone = self.place(principale, bouton)
        return QPoint(zone.center().x(), zone.top() + int(zone.height() * hauteur))

    def test_double_clic_sur_enregistrer(self):
        for principale in self.fenetres():
            faux = mock.Mock(duree=1.0)
            faux.pistes = []

            def ouvrir(fenetre=principale, enregistreur=faux):
                fenetre.enregistreur = enregistreur
                return enregistreur

            with mock.patch.object(principale, "ouvrir_enregistreur", ouvrir):
                point = self.endroit(principale, principale.bouton_audio)
                self.clic(principale, point)
                self.clic(principale, point)
                self.assertIs(principale.enregistreur, faux)
                faux.arreter.assert_not_called()
                self.assertTrue(principale.bouton_arreter.isVisible())
            principale.horloge.stop()
            # Passé le délai, un clic arrête bien l'enregistrement.
            principale.garde.debut -= 10
            with mock.patch.object(app, "creer_mp3", lambda a, b, sortie: sortie.write_bytes(b"")):
                self.clic(principale, point)
                self.assertIsNone(principale.enregistreur)
                principale.tache.wait()
                application.processEvents()

    def test_double_clic_sur_arreter_puis_sur_la_reponse(self):
        for principale in self.fenetres():
            suite = self.arreter(principale)
            question = principale.question
            for bouton in (question.oui, question.non):
                self.clic(principale, self.endroit(principale, bouton))
                self.assertTrue(self.en_question(principale))
            self.assertIsNone(principale.reponse)
            self.creer(principale, suite)
            self.assertTrue(principale.micro.exists())
            self.assertTrue(principale.son_pc.exists())
            # Passé le délai, la réponse compte ; son second clic ne relance rien.
            point = self.endroit(principale, question.non)
            principale.garde.debut -= 10
            with mock.patch.object(principale, "demarrer") as appel, mock.patch.object(
                app, "lister_ecrans", lambda: [ECRAN]
            ):
                self.clic(principale, point)
                self.assertFalse(self.en_question(principale))
                self.clic(principale, point)
                appel.assert_not_called()
            self.assertFalse(principale.micro.exists())

    def test_transcription_non_installee(self):
        for principale in self.fenetres():
            with mock.patch.object(app, "transcription_installee", lambda: False):
                suite = self.arreter(principale)
                self.assertFalse(self.en_question(principale))
                self.creer(principale, suite)
            self.assertIn("non installée", principale.etat.text())
            self.assertTrue((principale.dossier / "enregistrement.mp3").exists())


class TestEcranFichier(Deux):
    """« Transcrire un fichier » dans la fenêtre principale."""

    def fichier(self, nom="reunion_exemple.mp4"):
        chemin = self.racine / nom
        chemin.write_bytes(b"x")
        return chemin

    def depot(self, fichier):
        evenement = mock.Mock()
        donnees = QMimeData()
        donnees.setUrls([QUrl.fromLocalFile(str(fichier))])
        evenement.mimeData.return_value = donnees
        return evenement

    def lacher(self, principale, fichier):
        for methode in (principale.dragEnterEvent, principale.dropEvent):
            evenement = self.depot(fichier)
            methode(evenement)
            evenement.acceptProposedAction.assert_called_once()
        application.processEvents()

    def test_sur_place_puis_annuler(self):
        for principale in self.fenetres():
            avant = principale.size()
            principale.bouton_fichier.click()
            application.processEvents()
            page = principale.pages.currentWidget()
            self.assertIsInstance(page, fenetre_fichier.PageFichier)
            self.assertIsNone(QApplication.activeModalWidget())
            self.assertEqual(principale.size(), avant)
            self.assertFalse(page.principal.isEnabled())
            QTest.keyClick(page.parcourir_bouton, Qt.Key_Escape)
            self.assertIs(principale.pages.currentWidget(), principale.accueil)

    def test_choisir_et_transcrire(self):
        fichier = self.fichier()
        for principale in self.fenetres():
            principale.bouton_fichier.click()
            page = principale.pages.currentWidget()
            with mock.patch.object(fenetre_fichier, "QFileDialog") as boite:
                boite.getOpenFileName.return_value = (str(fichier), "")
                page.parcourir_bouton.click()
            page.langue.boutons["en"].setChecked(True)
            page.personnes.setValue(3)
            with mock.patch.object(principale, "lancer_fichier") as lancer:
                page.principal.click()
            lancer.assert_called_once_with(fichier, "en", 3)
            self.assertIs(principale.pages.currentWidget(), principale.accueil)

    def test_depot(self):
        a, b = self.fichier("a.mp3"), self.fichier("b.mp3")
        for principale in self.fenetres():
            self.lacher(principale, a)
            page = principale.pages.currentWidget()
            self.assertEqual(page.fichier, a)
            self.lacher(principale, b)  # un second dépôt remplace le fichier
            self.assertIs(principale.pages.currentWidget(), page)
            self.assertEqual(page.fichier, b)

    def test_depot_refuse_pendant_un_travail(self):
        fichier = self.fichier()
        for principale in self.fenetres():
            for attribut in ("enregistreur", "tache"):
                setattr(principale, attribut, object())
                principale.actualiser_boutons()
                with mock.patch.object(app, "QMessageBox") as boite:
                    self.lacher(principale, fichier)
                self.assertEqual(boite.method_calls, [])
                self.assertIs(principale.pages.currentWidget(), principale.accueil)
                self.assertTrue(principale.avis.isVisible())
                self.assertEqual(principale.avis.text(), app.OCCUPE)
                principale.afficher_alerte("")  # la surveillance de l'écran ne l'efface pas
                self.assertTrue(principale.avis.isVisible())
                setattr(principale, attribut, None)
                principale.actualiser_boutons()
                self.assertFalse(principale.avis.isVisible())

    def test_voix_non_installees(self):
        with mock.patch.object(fenetre_fichier.voix, "modele_present", lambda: False):
            for principale in self.fenetres():
                principale.transcrire_fichier(self.fichier())
                page = principale.pages.currentWidget()
                avant = principale.size()
                self.assertFalse(page.note.isVisible())
                page.personnes.setValue(2)
                application.processEvents()
                self.assertTrue(page.note.isVisible())
                self.assertEqual(principale.size(), avant)

    def test_transcription_non_installee(self):
        for principale in self.fenetres():
            with (
                mock.patch.object(app, "transcription_installee", lambda: False),
                mock.patch.object(app, "QMessageBox") as boite,
            ):
                principale.bouton_fichier.click()
                page = principale.pages.currentWidget()
                self.assertEqual(boite.method_calls, [])
                self.assertEqual(page.principal.text(), "Ajouter la transcription")
                with mock.patch.object(principale, "ajouter_option") as ajouter:
                    page.principal.click()
                ajouter.assert_called_once_with(principale.revenir_accueil)
                page.annuler.click()

    def test_avancement_fin_et_erreur(self):
        for principale in self.fenetres():
            principale.avancement.show()
            principale.barre.setValue(420)
            self.assertEqual(principale.pourcent.text(), "42 %")
            sortie = self.racine / "reunion_exemple_transcription.txt"
            with mock.patch.object(app.os, "startfile") as ouvrir:
                principale.fichier_transcrit(sortie)
            ouvrir.assert_called_once_with(sortie)  # ouverture automatique gardée
            self.assertIn(sortie.name, principale.etat.text())
            self.assertEqual(principale.etat.toolTip(), str(sortie))
            principale.echec_fichier("Ce fichier ne contient pas de son.")
            self.assertIn("pas été modifié", principale.alerte.text())
            self.assertEqual(principale.etat.toolTip(), "")


class TestSansBoites(Deux):
    def test_fermer_pendant_un_appel(self):
        for principale in self.fenetres():
            principale.enregistreur = object()
            with mock.patch.object(app, "QMessageBox") as boite:
                self.assertFalse(principale.close())
            self.assertEqual(boite.method_calls, [])
            self.assertEqual(principale.avis.text(), app.ARRETER_AVANT)
            principale.enregistreur = None

    def test_dossier_impossible_et_erreur_inattendue(self):
        for principale in self.fenetres():
            with (
                mock.patch.object(app, "QMessageBox") as boite,
                mock.patch.object(app, "nouveau_dossier", side_effect=OSError("essai")),
            ):
                principale.demarrer()
                self.assertIn("essai", principale.alerte.text())
                with mock.patch.object(app.traceback, "print_exception"):
                    app.signaler_erreur(ValueError, ValueError("boum"), None)
            self.assertEqual(boite.method_calls, [])
            self.assertEqual(principale.avis.text(), "Erreur inattendue : boum")
            principale.close()

    def test_pas_de_points_de_suspension(self):
        for francais, anglais in langue.ANGLAIS.items():
            for texte in (francais, anglais):
                self.assertNotIn("...", texte)
                self.assertNotIn("…", texte)


class TestApercu(Base):
    def ouvrir(self, style="cyber"):
        self.addCleanup(setattr, theme_cyber, "STYLE_ACTIF", theme_cyber.STYLE_ACTIF)
        theme_cyber.STYLE_ACTIF = style
        image = QImage(640, 360, QImage.Format_RGB32)
        image.fill(QColor("#123456"))
        self.enregistrees = []
        fenetre = apercu.Apercu(image, self.enregistrees.append)
        fenetre.resize(800, 600)
        fenetre.show()
        fenetre.activateWindow()
        application.processEvents()
        return fenetre

    def ecrire(self, fenetre, texte="Bonjour"):
        fenetre.choisir_outil("texte")
        fenetre.toile._ouvrir_champ(QPointF(fenetre.toile.width() / 2, 60))
        QTest.keyClicks(fenetre.toile.champ, texte)
        return fenetre.toile.champ

    def test_outils_et_reclic(self):
        for style in ("cyber", "classique"):
            fenetre = self.ouvrir(style)
            for bouton in fenetre.boutons_outils.values():
                self.assertFalse(bouton.icon().isNull())
            bouton = fenetre.boutons_outils["fleche"]
            bouton.click()
            self.assertEqual(fenetre.toile.outil, "fleche")
            bouton.click()
            self.assertIsNone(fenetre.toile.outil)
            self.assertFalse(bouton.isChecked())

    def test_palette_sur_place(self):
        fenetre = self.ouvrir()
        self.assertFalse(fenetre.palette_couleurs.isVisible())
        fenetre.autre.click()
        self.assertTrue(fenetre.palette_couleurs.isVisible())
        self.assertFalse(fenetre.autre.isChecked())
        self.assertIsNone(QApplication.activeModalWidget())
        self.assertEqual(len(fenetre.nuances), 48)
        couleur = apercu.NUANCES[5]
        fenetre.nuances[couleur].click()
        self.assertEqual(fenetre.toile.couleur.name(), couleur)
        self.assertEqual(fenetre.code.text(), couleur)
        self.assertTrue(fenetre.autre.isChecked())
        fenetre.autre.click()
        self.assertFalse(fenetre.palette_couleurs.isVisible())
        self.assertTrue(fenetre.autre.isChecked())

    def test_code_couleur(self):
        fenetre = self.ouvrir()
        fenetre.autre.click()
        fenetre.code.setFocus()
        fenetre.code.selectAll()
        QTest.keyClicks(fenetre.code, "#00FF7f")
        self.assertEqual(fenetre.toile.couleur.name(), "#00ff7f")
        self.assertTrue(fenetre.code.hasFocus())
        fenetre.code.selectAll()
        QTest.keyClicks(fenetre.code, "#zzzzzz")
        self.assertEqual(fenetre.toile.couleur.name(), "#00ff7f")
        self.assertTrue(fenetre.code_faux.isVisible())
        fenetre.code.selectAll()
        QTest.keyClicks(fenetre.code, "#12")
        QTest.keyClick(fenetre.code, Qt.Key_Return)
        self.assertEqual(fenetre.toile.couleur.name(), "#00ff7f")
        self.assertTrue(fenetre.code_faux.isVisible())
        fenetre.choisir_couleur(apercu.COULEURS["Vert"])
        self.assertFalse(fenetre.code_faux.isVisible())

    def test_clavier_pendant_une_saisie(self):
        fenetre = self.ouvrir()
        rectangle = apercu.Retouche(
            "rectangle", (QPointF(1, 1), QPointF(90, 90)), QColor("red")
        )
        fenetre.toile.ajouter(rectangle)
        champ = self.ecrire(fenetre)
        QTest.keyClick(champ, Qt.Key_Z, Qt.ControlModifier)
        self.assertIsNotNone(fenetre.toile.champ)
        self.assertEqual(len(fenetre.toile.historique), 2)  # le rectangle reste
        fenetre.defaire_clavier()  # même si le raccourci atteint la fenêtre
        self.assertEqual(len(fenetre.toile.historique), 2)
        champ.setText("Bonjour")
        QTest.keyClick(champ, Qt.Key_Escape)  # Échap garde le texte
        self.assertIsNone(fenetre.toile.champ)
        self.assertEqual(fenetre.toile.historique[-1].retouches[-1].texte, "Bonjour")
        self.assertTrue(fenetre.isVisible())
        # Pendant la saisie d'un code couleur, avec un texte en cours.
        champ = self.ecrire(fenetre, "Encore")
        fenetre.autre.click()
        fenetre.code.setFocus()
        fenetre.code.selectAll()
        QTest.keyClicks(fenetre.code, "#0000ff")
        self.assertTrue(fenetre.code.hasFocus())
        QTest.keyClick(fenetre.code, Qt.Key_Z, Qt.ControlModifier)
        self.assertEqual(len(fenetre.toile.historique), 3)
        fenetre.code.setFocus()
        QTest.keyClick(fenetre.code, Qt.Key_Escape)
        self.assertEqual(fenetre.toile.champ.text(), "Encore")
        self.assertEqual(len(fenetre.toile.historique), 3)

    def test_raccourcis_habituels(self):
        fenetre = self.ouvrir()
        fenetre.choisir_outil("dessin")
        fenetre.toile.ajouter(apercu.Retouche("dessin", (QPointF(5, 5),), QColor("red")))
        fenetre.bouton_enregistrer.setFocus()
        QTest.keyClick(fenetre.bouton_enregistrer, Qt.Key_Escape)
        self.assertIsNone(fenetre.toile.outil)
        QTest.keyClick(fenetre.bouton_enregistrer, Qt.Key_Z, Qt.ControlModifier)
        self.assertEqual(len(fenetre.toile.historique), 1)
        QTest.keyClick(fenetre.bouton_enregistrer, Qt.Key_S, Qt.ControlModifier)
        self.assertEqual(len(self.enregistrees), 1)

    def test_image_enregistree_intacte(self):
        image = QImage(1234, 777, QImage.Format_RGB32)
        for x in range(0, 1234, 7):
            image.setPixelColor(x, x % 777, QColor(x % 256, 80, 200))
        with mock.patch.object(
            capture_ecran.QStandardPaths, "writableLocation", return_value=str(self.racine)
        ):
            chemins = []
            fenetre = apercu.Apercu(
                image,
                lambda i: chemins.append(
                    capture_ecran.enregistrer_sur_bureau(i, capture_ecran.datetime.now())
                ),
            )
            fenetre.ouvrir(application.primaryScreen())  # image réduite à l'affichage
            fenetre.enregistrer()
        relue = QImage(str(chemins[0])).convertToFormat(QImage.Format_RGB32)
        self.assertEqual(relue, image)

    def test_echec_sur_place(self):
        def refuser(_):
            raise OSError("Accès refusé")

        fenetre = apercu.Apercu(QImage(64, 64, QImage.Format_RGB32), refuser)
        fenetre.show()
        fenetre.bouton_enregistrer.click()
        self.assertTrue(fenetre.isVisible())
        self.assertIn("Accès refusé", fenetre.erreur.text())
        langue.changer_langue("en")
        self.assertTrue(fenetre.erreur.text().startswith("Saving failed."))
        self.assertEqual(fenetre.autre.text(), "Other colour")

    def test_apercu_ferme_libere(self):
        principale = app.Fenetre()
        capture = principale.capture
        capture.date = None
        references = []
        for _ in range(3):
            capture._ouvrir_apercu(QImage(64, 64, QImage.Format_RGB32))
            references.append(weakref.ref(capture.apercus[-1]))
            capture.apercus[-1].close()
            application.sendPostedEvents(None, QEvent.DeferredDelete)
        gc.collect()
        self.assertEqual(capture.apercus, [])
        self.assertFalse(
            [w for w in application.topLevelWidgets() if isinstance(w, apercu.Apercu)]
        )
        self.assertEqual([r() for r in references], [None] * 3)


if __name__ == "__main__":
    unittest.main()
