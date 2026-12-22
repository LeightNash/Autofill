"""Autofill : fenêtre principale."""

import ctypes
import os
import sys
import tempfile
import time
import traceback
from datetime import datetime
from importlib.util import find_spec
from pathlib import Path

RACINE = Path(__file__).parent
if sys.stdout is None or sys.stderr is None:  # lancé sans fenêtre noire
    journal = RACINE / "journal.txt"
    # On garde les erreurs des lancements précédents, sans laisser grossir le fichier.
    garder = journal.exists() and journal.stat().st_size < 1_000_000
    sys.stdout = sys.stderr = open(
        journal, "a" if garder else "w", encoding="utf-8", buffering=1
    )
    print(f"--- Lancement du {datetime.now():%d/%m/%Y à %Hh%M}")

from PySide6.QtCore import QProcess, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLayout,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import reglages
import theme_cyber
import voix
from capture_audio import (
    Enregistreur,
    ErreurCapture,
    lister_appareils,
    noms_par_defaut,
)
from capture_ecran import ZoneCapture
from ecran import CaptureEcran, lister_ecrans
from fenetre_fichier import FenetreFichier, fichier_depose
from fenetre_reglages import FenetreReglages
from langue import changer_langue, langue_actuelle, poser, tr
from montage import ErreurMontage, creer_mp3, creer_mp4, extraire_son

TITRE = "Autofill"

STYLE = """
QWidget { font-family: 'Segoe UI'; font-size: 14px; }
QLabel#duree { font-size: 54px; font-weight: 600; }
QLabel#titre { font-size: 17px; font-weight: 600; }
QFrame#separateur { background: #343847; border: none; max-height: 1px; }
QLabel#etat { color: #a3a8b8; }
QLabel#alerte { background: #4a3413; color: #ffd48a; border-radius: 6px; padding: 10px; }
QLabel#depot { background: #2b2e3a; border: 2px dashed #7c9cff; border-radius: 6px; padding: 10px; }
QPushButton { background: #343847; border: none; border-radius: 6px; padding: 13px 18px; }
QPushButton:hover { background: #434859; }
QPushButton:focus { border: 2px solid #7c9cff; padding: 11px 16px; }
QPushButton:disabled { background: #272a35; color: #6d7283; }
QPushButton#principal, QPushButton:checked { background: #3d63dd; }
QPushButton#principal:hover { background: #4d73ec; }
QPushButton#arreter:enabled { background: #c9373f; font-weight: 600; }
QPushButton#arreter:enabled:hover { background: #dc4951; }
QPushButton#principal:disabled { background: #272a35; }
QProgressBar { background: #2b2e3a; border: none; border-radius: 4px; text-align: center; }
QProgressBar::chunk { background: #3d63dd; border-radius: 4px; }
QProgressBar#niveau { max-height: 8px; min-height: 8px; }
QProgressBar#niveau::chunk { background: #3fb56f; }
QMenu::item { padding: 11px 18px; }
QMenu::item:selected { background: #3d63dd; }
QPushButton#source { padding: 4px 0; font-size: 12px; font-weight: 600; min-width: 48px; }
QPushButton#source { background: #8c3a40; }
QPushButton#source:hover { background: #a3464d; }
QPushButton#source:checked { background: #2f8f57; }
QPushButton#source:checked:hover { background: #38a566; }
QPushButton#langue { padding: 5px 10px; font-size: 12px; }
QSpinBox { min-width: 70px; min-height: 30px; }
"""


def titre(texte):
    etiquette = poser(QLabel(), texte)
    etiquette.setObjectName("titre")
    return etiquette


def transcription_installee():
    """La transcription est une option de l'installateur."""
    return find_spec("faster_whisper") is not None


def nouveau_dossier(parent, date):
    """Crée le dossier AAAA-MM-JJ_HHhMM dans `parent` (suivi de _2, _3 s'il existe)."""
    nom = f"{date:%Y-%m-%d_%Hh%M}"
    numero = 1
    while True:
        dossier = parent / (nom if numero == 1 else f"{nom}_{numero}")
        try:
            dossier.mkdir(parents=True)
            return dossier
        except FileExistsError:
            numero += 1


def nom_libre(dossier, nom):
    """Chemin de « nom.txt » dans `dossier`, ou « nom_2.txt » s'il existe déjà."""
    chemin, numero = dossier / f"{nom}.txt", 2
    while chemin.exists():
        chemin = dossier / f"{nom}_{numero}.txt"
        numero += 1
    return chemin


class Annulation(Exception):
    """L'application se ferme pendant un traitement."""


class Tache(QThread):
    """Exécute un travail long sans bloquer la fenêtre."""

    progression = Signal(float)
    avertissement = Signal(str)
    reussie = Signal(object)
    echouee = Signal(str)

    def __init__(self, travail, parent):
        super().__init__(parent)
        self.travail = travail

    def avancer(self, fraction):
        if self.isInterruptionRequested():
            raise Annulation
        self.progression.emit(fraction)

    def run(self):
        try:
            resultat = self.travail(self)
        except Annulation:
            return
        except Exception as e:
            traceback.print_exc()
            self.echouee.emit(str(e) or type(e).__name__)
        else:
            # Si l'on quitte, ne pas lancer la suite (la transcription) après la fermeture.
            if not self.isInterruptionRequested():
                self.reussie.emit(resultat)


class FenetreQuestions(QDialog):
    """Demande s'il faut transcrire, dans quelle langue et pour combien de personnes."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Transcription"))
        question = poser(QLabel(), "Voulez-vous transcrire cet enregistrement ?")
        question.setObjectName("titre")

        self.francais = poser(QRadioButton(), "Français")
        self.anglais = poser(QRadioButton(), "Anglais")
        self.francais.setChecked(True)
        groupe = QButtonGroup(self)
        groupe.addButton(self.francais)
        groupe.addButton(self.anglais)
        langues = QHBoxLayout()
        langues.setSpacing(18)
        langues.addWidget(self.francais)
        langues.addWidget(self.anglais)
        langues.addStretch()

        self.participants = QSpinBox()
        self.participants.setRange(2, 20)
        self.participants.setValue(2)
        self.note = poser(
            QLabel(),
            "Le modèle de reconnaissance des voix n'est pas installé. Toutes les "
            "autres personnes seront notées « Intervenant 1 ». Pour l'installer : "
            "Réglages (⚙), « Ajouter une option ».",
        )
        self.note.setObjectName("etat")
        self.note.setWordWrap(True)
        self.note.setFixedWidth(380)
        self.participants.valueChanged.connect(
            lambda n: self.note.setVisible(n > 2 and not voix.modele_present())
        )
        self.note.hide()

        grille = QGridLayout()
        grille.addWidget(poser(QLabel(), "Langue"), 0, 0)
        grille.addLayout(langues, 0, 1)
        grille.addWidget(poser(QLabel(), "Participants, vous compris"), 1, 0)
        grille.addWidget(self.participants, 1, 1, Qt.AlignLeft)
        grille.setHorizontalSpacing(24)
        grille.setVerticalSpacing(14)

        oui = poser(QPushButton(), "Oui, transcrire")
        oui.setObjectName("principal")
        oui.setDefault(True)
        oui.clicked.connect(self.accept)
        non = poser(QPushButton(), "Non")
        non.setAutoDefault(False)
        non.clicked.connect(self.reject)
        boutons = QHBoxLayout()
        boutons.addStretch()
        boutons.addWidget(non)
        boutons.addWidget(oui)

        page = QVBoxLayout(self)
        page.setSizeConstraint(QLayout.SetFixedSize)  # s'adapte quand la note apparaît
        page.setContentsMargins(24, 24, 24, 24)
        page.setSpacing(20)
        page.addWidget(question)
        page.addLayout(grille)
        page.addWidget(self.note)
        page.addLayout(boutons)

    def langue(self):
        return "fr" if self.francais.isChecked() else "en"


class Fenetre(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(TITRE)
        self.enregistreur = None
        self.ecran = None
        self.tache = None
        self.choix_appareils = {}
        self.reglages = reglages.ouvrir_reglages()
        changer_langue(self.reglages.value("langue", "fr"))

        self.duree = QLabel("00:00:00", alignment=Qt.AlignCenter)
        self.duree.setObjectName("duree")
        self.etat = poser(QLabel(alignment=Qt.AlignCenter), "Prêt à enregistrer")
        self.etat.setObjectName("etat")
        self.etat.setWordWrap(True)
        self.alerte = QLabel()
        self.alerte.setObjectName("alerte")
        self.alerte.setWordWrap(True)
        self.alerte.hide()

        self.niveaux = []
        grille = QGridLayout()
        grille.setHorizontalSpacing(14)
        self.appareils = []  # noms des périphériques, son du PC puis micro
        self.boutons_source = []
        for n, nom in enumerate(("Son du PC", "Micro")):
            ligne = 2 * n
            barre = QProgressBar(textVisible=False, maximum=100)
            barre.setObjectName("niveau")
            grille.addWidget(poser(QLabel(), nom), ligne, 0)
            grille.addWidget(barre, ligne, 1)
            self.niveaux.append(barre)
            bouton = QPushButton("ON", checkable=True, checked=True)
            bouton.setObjectName("source")
            poser(bouton, "Coupe ou remet ce son dans l'enregistrement.", "setToolTip")
            bouton.toggled.connect(lambda actif, n=n: self.couper_source(n, not actif))
            grille.addWidget(bouton, ligne, 2)
            self.boutons_source.append(bouton)
            appareil = QLabel()
            appareil.setObjectName("etat")
            appareil.setWordWrap(True)
            grille.addWidget(appareil, ligne + 1, 0, 1, 3)
            self.appareils.append(appareil)

        self.bouton_audio = poser(QPushButton(), "Enregistrer l'audio (MP3)")
        self.bouton_audio.setObjectName("principal")
        self.bouton_video = poser(QPushButton(), "Enregistrer avec l'écran (MP4)")
        self.bouton_arreter = poser(QPushButton(), "Arrêter")
        self.bouton_arreter.setObjectName("arreter")
        self.bouton_dossier = poser(QPushButton(), "Ouvrir le dossier")
        poser(self.bouton_dossier, "Ouvrir le dossier des enregistrements", "setToolTip")
        self.bouton_fichier = poser(QPushButton(), "Transcrire un fichier")
        poser(
            self.bouton_fichier,
            "MP3, MP4... Choisis un fichier, ou glisse-le dans cette fenêtre.",
            "setToolTip",
        )
        self.bouton_fichier.clicked.connect(lambda: self.transcrire_fichier())
        self.setAcceptDrops(True)
        self.bouton_audio.clicked.connect(lambda: self.demarrer())
        self.bouton_video.clicked.connect(self.choisir_ecran)
        self.bouton_arreter.clicked.connect(self.arreter)
        self.bouton_dossier.clicked.connect(self.ouvrir_dossier)

        self.barre = QProgressBar(maximum=1000)
        self.barre.hide()

        page = QVBoxLayout()
        page.setContentsMargins(28, 22, 28, 28)
        page.setSpacing(12)
        boutons_entete = []
        self.boutons_langue = {}
        groupe = QButtonGroup(self)
        for code, nom in (("fr", "Français"), ("en", "English")):
            bouton = QPushButton(code.upper(), checkable=True, toolTip=nom)
            bouton.setObjectName("langue")
            bouton.setChecked(code == langue_actuelle())
            bouton.clicked.connect(lambda _=False, c=code: self.choisir_langue(c))
            groupe.addButton(bouton)
            boutons_entete.append(bouton)
            self.boutons_langue[code] = bouton
        self.bouton_reglages = QPushButton("⚙")
        self.bouton_reglages.setObjectName("langue")
        poser(self.bouton_reglages, "Réglages", "setToolTip")
        self.bouton_reglages.clicked.connect(self.ouvrir_fenetre_reglages)
        boutons_entete.append(self.bouton_reglages)
        if theme_cyber.STYLE_ACTIF == "cyber":
            page.addLayout(theme_cyber.entete_logo(boutons_entete))
            page.addSpacing(6)
            page.addWidget(titre("Enregistrement"))
        else:
            entete = QHBoxLayout()
            entete.setSpacing(4)
            entete.addWidget(titre("Enregistrement"))
            entete.addStretch()
            for bouton in boutons_entete:
                entete.addWidget(bouton)
            page.addLayout(entete)
        page.addWidget(self.duree)
        page.addWidget(self.etat)
        page.addWidget(self.barre)
        page.addWidget(self.alerte)
        page.addLayout(grille)
        page.addSpacing(8)
        for bouton in (
            self.bouton_audio,
            self.bouton_video,
            self.bouton_arreter,
        ):
            page.addWidget(bouton)
        # Côte à côte : la fenêtre doit tenir sur l'écran d'un portable.
        ligne_fichiers = QHBoxLayout()
        ligne_fichiers.setSpacing(12)
        ligne_fichiers.addWidget(self.bouton_fichier, 1)
        ligne_fichiers.addWidget(self.bouton_dossier, 1)
        page.addLayout(ligne_fichiers)
        separateur = QFrame()
        separateur.setObjectName("separateur")
        page.addSpacing(10)
        page.addWidget(separateur)
        page.addSpacing(4)
        page.addWidget(titre("Capture"))
        self.capture = ZoneCapture()
        page.addWidget(self.capture)
        page.addStretch()
        centre = theme_cyber.FondCyber() if theme_cyber.STYLE_ACTIF == "cyber" else QWidget()
        centre.setObjectName("centre")
        centre.setLayout(page)
        self.setCentralWidget(centre)
        self.setMinimumWidth(460)

        self.horloge = QTimer(self, interval=100)
        self.horloge.timeout.connect(self.rafraichir)
        self.actualiser_boutons()
        # Au repos, on suit les changements de casque ou de micro dans Windows.
        self.veille = QTimer(self, interval=3000)
        self.veille.timeout.connect(self.suivre_appareils)
        self.veille.start()
        self.suivre_appareils()

    # Affichage

    def choisir_langue(self, code):
        changer_langue(code)
        self.reglages.setValue("langue", code)
        self.reglages.sync()

    def ouvrir_fenetre_reglages(self):
        avant = reglages.lire().theme
        fenetre = FenetreReglages(reglages.lire(), self)
        if fenetre.exec():
            reglages.ecrire(fenetre.reglages())
            if fenetre.ajouter_option:
                fenetre.deleteLater()
                self.ajouter_option()
                return
        fenetre.deleteLater()
        if reglages.lire().theme != avant:
            self.proposer_relance()

    def ajouter_option(self):
        """Ferme Autofill et ouvre l'installateur, qui le rouvrira à la fin."""
        if self.tache is not None:
            QMessageBox.information(
                self,
                TITRE,
                tr("Un enregistrement ou un traitement est en cours. Réessaie quand il sera fini."),
            )
            return
        reponse = QMessageBox.question(
            self,
            TITRE,
            tr(
                "Autofill va se fermer, puis une fenêtre te proposera les options avec leur "
                "poids. Il se rouvrira à la fin. Continuer ?"
            ),
        )
        if reponse != QMessageBox.Yes:
            return
        try:
            os.startfile(RACINE / "Ajouter_des_options.bat", arguments="-Relancer")
        except OSError as e:
            self.afficher_alerte(f"L'installateur ne s'est pas ouvert. Détail : {e}")
            return
        self.close()

    def proposer_relance(self):
        """Le thème se choisit au lancement : on propose de relancer l'app."""
        if self.tache is not None:
            QMessageBox.information(
                self,
                TITRE,
                tr(
                    "Le nouveau thème s'affichera quand le traitement en cours sera fini et "
                    "qu'Autofill sera relancé."
                ),
            )
            return
        reponse = QMessageBox.question(
            self,
            TITRE,
            tr("Le nouveau thème s'affichera au prochain lancement d'Autofill. Relancer maintenant ?"),
        )
        if reponse == QMessageBox.Yes:
            QProcess.startDetached(
                sys.executable, [str(RACINE / "app.py"), *sys.argv[1:]], str(RACINE)
            )
            self.close()

    def actualiser_boutons(self):
        libre = self.enregistreur is None and self.tache is None
        self.bouton_audio.setEnabled(libre)
        self.bouton_video.setEnabled(libre)
        self.bouton_fichier.setEnabled(libre)
        self.bouton_arreter.setEnabled(self.enregistreur is not None)
        self.bouton_reglages.setEnabled(self.enregistreur is None)

    def suivre_appareils(self):
        """Affiche les périphériques que le prochain enregistrement utilisera."""
        # Jamais pendant un traitement : un autre fil peut être en train de fermer l'audio.
        if self.enregistreur is not None or self.tache is not None:
            return
        if self.appareils[0].text() and (not self.isVisible() or self.isMinimized()):
            return
        depart = time.perf_counter()
        noms = noms_par_defaut()
        self.afficher_appareils((noms["pc"], noms["micro"]))
        # Si Windows est lent à répondre, on l'interroge moins souvent.
        duree = time.perf_counter() - depart
        self.veille.setInterval(max(3000, round(duree * 30_000)))

    def afficher_appareils(self, noms):
        for etiquette, nom in zip(self.appareils, noms):
            poser(
                etiquette,
                nom.removesuffix(" [Loopback]") if nom else "Aucun périphérique trouvé",
            )

    def couper_source(self, numero, coupe):
        self.boutons_source[numero].setText("OFF" if coupe else "ON")
        if self.enregistreur is not None:
            self.enregistreur.pistes[numero].coupe = coupe

    def afficher_alerte(self, message):
        poser(self.alerte, message)
        self.alerte.setVisible(bool(message))

    def rafraichir(self):
        s = int(self.enregistreur.secondes())
        self.duree.setText(f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}")
        for barre, piste in zip(self.niveaux, self.enregistreur.pistes):
            # La racine carrée rend les sons faibles visibles.
            barre.setValue(round(100 * piste.niveau**0.5))
        if probleme := self.enregistreur.probleme():
            self.afficher_alerte(f"{probleme} Arrête puis relance l'enregistrement.")
        elif self.ecran is not None:
            self.surveiller_ecran()

    def surveiller_ecran(self):
        try:
            active = self.ecran.surveiller()
        except (OSError, ErreurMontage) as e:
            print(f"Capture de l'écran : {e}")
            active = False
        self.afficher_alerte(
            ""
            if active
            else "L'écran n'est pas enregistré pour l'instant, je réessaie. "
            "L'audio continue normalement."
        )

    # Enregistrement

    def choisir_ecran(self):
        """Propose les écrans sous le bouton. Avec un seul écran, démarre aussitôt."""
        ecrans = lister_ecrans()
        if len(ecrans) == 1:
            self.demarrer(ecrans[0])
            return
        menu = QMenu(self)
        for ecran in ecrans:
            principal = " (principal)" if ecran.principal else ""
            action = menu.addAction(tr(f"Écran {ecran.numero}{principal}"))
            action.triggered.connect(lambda _=False, e=ecran: self.demarrer(e))
        menu.setMinimumWidth(self.bouton_video.width())
        menu.popup(self.bouton_video.mapToGlobal(self.bouton_video.rect().bottomLeft()))

    def demarrer(self, ecran=None):
        """Démarre l'enregistrement, avec l'image si un écran est donné."""
        self.afficher_alerte("")
        self.date = datetime.now()
        choix = reglages.lire()
        try:
            self.dossier = nouveau_dossier(choix.dossier_enregistrements(), self.date)
        except OSError as e:
            QMessageBox.critical(
                self, TITRE, tr(f"Impossible de créer le dossier : {e}")
            )
            return
        self.son_pc = self.dossier / "son_du_pc.wav"
        self.micro = self.dossier / "micro.wav"

        enregistreur = self.ouvrir_enregistreur()
        if enregistreur is None:
            for fichier in (self.son_pc, self.micro):
                fichier.unlink(missing_ok=True)
            self.dossier.rmdir()
            return
        self.enregistreur = enregistreur
        self.afficher_appareils(piste.appareil for piste in enregistreur.pistes)
        self.ecran = None
        if ecran is not None:
            self.ecran = CaptureEcran(
                self.dossier,
                ecran,
                choix.images_par_seconde,
                choix.qualite,
                choix.souris,
            )
            try:
                self.ecran.demarrer(enregistreur.debut)
            except (OSError, ErreurMontage) as e:
                print(f"Capture de l'écran : {e}")  # nouvel essai par l'horloge
        message = (
            f"Enregistrement de l'écran {ecran.numero} et du son en cours"
            if ecran is not None
            else "Enregistrement du son en cours"
        )
        if choix.dossier_introuvable():
            message += (
                "\nLe dossier choisi est introuvable, "
                "j'enregistre dans le dossier habituel."
            )
        poser(self.etat, message)
        self.horloge.start()
        self.actualiser_boutons()
        self.bouton_arreter.setFocus()

    def ouvrir_enregistreur(self):
        """Démarre la capture. Ne demande un périphérique que si elle échoue."""
        while True:
            try:
                enregistreur = Enregistreur(self.son_pc, self.micro, self.choix_appareils)
                # Une source coupée avant le départ l'est dès la première seconde.
                for piste, bouton in zip(enregistreur.pistes, self.boutons_source):
                    piste.coupe = not bouton.isChecked()
                enregistreur.demarrer()
                return enregistreur
            except ErreurCapture as e:
                appareils = lister_appareils(e.role) if e.role else []
                if not appareils:
                    QMessageBox.critical(
                        self,
                        TITRE,
                        tr(f"{e}\n\nAucun périphérique utilisable n'a été trouvé."),
                    )
                    return None
                # Numéroter évite de confondre deux périphériques du même nom.
                noms = [f"{i}. {nom}" for i, (nom, _) in enumerate(appareils, 1)]
                nom, valide = QInputDialog.getItem(
                    self,
                    tr("Choisir un périphérique"),
                    tr(f"{e}\n\nChoisis un autre périphérique :"),
                    noms,
                    editable=False,
                )
                if not valide:
                    self.choix_appareils.pop(e.role, None)
                    return None
                self.choix_appareils[e.role] = appareils[noms.index(nom)][1]

    def arreter(self):
        self.horloge.stop()
        enregistreur, self.enregistreur = self.enregistreur, None
        ecran, self.ecran = self.ecran, None
        for barre in self.niveaux:
            barre.setValue(0)
        for bouton in self.boutons_source:
            bouton.setChecked(True)  # évite un prochain call sans micro par oubli
        # Le choix ne vaut que pour cet enregistrement : les numéros peuvent changer.
        self.choix_appareils = {}
        self.reponse = None
        self.fichier_pret = False
        poser(self.etat, "Création du MP4..." if ecran else "Création du MP3...")

        def travail(tache):
            try:
                enregistreur.arreter()
            except ErreurCapture as e:
                tache.avertissement.emit(str(e))
            duree = enregistreur.duree
            mp3 = self.dossier / "enregistrement.mp3"
            if ecran is None:
                creer_mp3(self.son_pc, self.micro, mp3)
                return duree
            morceaux = ecran.arreter()
            try:
                creer_mp4(
                    morceaux,
                    self.son_pc,
                    self.micro,
                    self.dossier / "enregistrement.mp4",
                    duree,
                )
            except ErreurMontage as e:
                # On garde au moins le son, et les morceaux de vidéo s'il y en a.
                creer_mp3(self.son_pc, self.micro, mp3)
                tache.avertissement.emit(f"Le MP4 a échoué, j'ai créé un MP3. {e}")
            else:
                for morceau, _, _ in morceaux:
                    morceau.unlink(missing_ok=True)
            return duree

        self.lancer(travail, self.fichier_termine)

        # Le fichier se crée pendant que l'on répond aux questions.
        self.reponse = self.demander_transcription()
        self.continuer()

    def demander_transcription(self):
        """Renvoie (langue, participants), ou False pour ne pas transcrire."""
        if not transcription_installee():
            return False
        choix = reglages.lire()
        if choix.transcription == "jamais":
            return False
        if choix.transcription == "toujours":
            return (choix.transcription_langue, choix.transcription_participants)
        questions = FenetreQuestions(self)
        if questions.exec():
            return (questions.langue(), questions.participants.value())
        return False

    def lancer(self, travail, suite, echec=None):
        self.tache = Tache(travail, self)
        self.tache.avertissement.connect(self.afficher_alerte)
        self.tache.progression.connect(lambda f: self.barre.setValue(round(1000 * f)))
        self.tache.reussie.connect(suite)
        self.tache.echouee.connect(echec or self.echec)
        self.actualiser_boutons()
        self.tache.start()

    def fichier_termine(self, duree):
        self.duree_totale = duree
        self.fichier_pret = True
        self.continuer()

    def continuer(self):
        """Passe à la suite quand le fichier est prêt ET que l'utilisateur a répondu."""
        if not self.fichier_pret or self.reponse is None:
            return
        if self.reponse is False:
            self.supprimer_wav()
            self.terminer(
                "Enregistrement sauvegardé"
                if transcription_installee()
                else "Enregistrement sauvegardé (transcription non installée)"
            )
        else:
            self.transcrire(*self.reponse)

    # Transcription

    def transcrire(self, langue, participants):
        poser(self.etat, "Transcription en cours...")
        self.barre.setValue(0)
        self.barre.show()
        sortie = self.dossier / "transcription.txt"
        # Au-delà de 2 participants, une étape de plus : reconnaître les voix.
        etapes = 3 if participants > 2 and voix.modele_present() else 2
        self.garder_wav = False

        def travail(tache):
            # Chargé ici pour que la fenêtre s'ouvre vite.
            from transcription import Transcripteur, ecrire_fichier, fusionner

            transcripteur = Transcripteur(signaler=tache.avertissement.emit)
            moi, autres = (
                transcripteur.transcrire(
                    chemin, langue, lambda f, i=i: tache.avancer((i + f) / etapes)
                )
                for i, chemin in enumerate((self.micro, self.son_pc))
            )
            transcripteur = None  # libère la carte graphique
            intervenants = {"Intervenant 1": autres}
            if etapes == 3 and autres:
                try:
                    tours = voix.reconnaitre(
                        self.son_pc,
                        participants - 1,
                        tache.avertissement.emit,
                        lambda f: tache.avancer((2 + f) / etapes),
                    )
                    intervenants = voix.attribuer(autres, tours)
                except voix.ErreurVoix as e:
                    self.garder_wav = True
                    tache.avertissement.emit(
                        "La reconnaissance des voix a échoué : les autres personnes sont "
                        "toutes notées « Intervenant 1 ». Les pistes d'origine (WAV) "
                        f"sont conservées. Détail : {e}"
                    )
            prises = fusionner({"Moi": moi, **intervenants})
            ecrire_fichier(
                sortie, prises, self.date, self.duree_totale, participants
            )
            return sortie

        self.lancer(travail, self.transcription_terminee)

    def transcription_terminee(self, sortie):
        if not self.garder_wav:
            self.supprimer_wav()
        self.terminer("Enregistrement et transcription terminés")
        os.startfile(sortie)

    # Transcription d'un fichier déjà présent sur le PC

    def dragEnterEvent(self, evenement):
        if fichier_depose(evenement.mimeData()):
            evenement.acceptProposedAction()

    def dropEvent(self, evenement):
        if fichier := fichier_depose(evenement.mimeData()):
            evenement.acceptProposedAction()
            # Après le dépôt, sinon l'Explorateur reste bloqué par notre fenêtre.
            QTimer.singleShot(0, lambda: self.transcrire_fichier(fichier))

    def transcrire_fichier(self, fichier=None):
        if self.enregistreur is not None or self.tache is not None:
            QMessageBox.information(
                self,
                TITRE,
                tr("Un enregistrement ou un traitement est en cours. Réessaie quand il sera fini."),
            )
            return
        if not transcription_installee():
            reponse = QMessageBox.question(
                self, TITRE, tr("La transcription n'est pas installée. Veux-tu l'ajouter ?")
            )
            if reponse == QMessageBox.Yes:
                self.ajouter_option()
            return
        fenetre = FenetreFichier(self, fichier)
        valide = fenetre.exec()
        fenetre.deleteLater()
        if valide:
            self.lancer_fichier(
                fenetre.fichier, fenetre.langue(), fenetre.personnes.value()
            )

    def lancer_fichier(self, fichier, langue, personnes):
        self.afficher_alerte("")
        poser(self.etat, "Transcription du fichier en cours...")
        self.barre.setValue(0)
        self.barre.show()
        separer = personnes > 1 and voix.modele_present()
        etapes = 2 if separer else 1
        secours = reglages.lire().dossier_enregistrements()

        def travail(tache):
            # L'original est seulement lu. On travaille sur une copie du son.
            with tempfile.TemporaryDirectory(prefix="autofill_") as temporaire:
                son = Path(temporaire) / "son.wav"
                duree = extraire_son(fichier, son)
                tache.avancer(0.0)
                from transcription import Transcripteur, ecrire_texte_fichier

                transcripteur = Transcripteur(signaler=tache.avertissement.emit)
                mots = transcripteur.transcrire(
                    son, langue, lambda f: tache.avancer(f / etapes)
                )
                transcripteur = None  # libère la carte graphique
                intervenants = {"": mots}
                if separer and mots:
                    try:
                        tours = voix.reconnaitre(
                            son,
                            personnes,
                            tache.avertissement.emit,
                            lambda f: tache.avancer((1 + f) / etapes),
                        )
                        intervenants = voix.attribuer(mots, tours)
                    except voix.ErreurVoix as e:
                        tache.avertissement.emit(
                            "La séparation des voix a échoué : le texte ne dit pas qui "
                            f"parle. Détail : {e}"
                        )
            nom = f"{fichier.stem}_transcription"
            contenu = (fichier, datetime.now(), duree, intervenants)
            try:
                sortie = nom_libre(fichier.parent, nom)
                ecrire_texte_fichier(sortie, *contenu)
            except OSError:  # clé USB protégée, par exemple
                secours.mkdir(parents=True, exist_ok=True)
                sortie = nom_libre(secours, nom)
                ecrire_texte_fichier(sortie, *contenu)
            return sortie

        self.lancer(travail, self.fichier_transcrit, self.echec_fichier)

    def fichier_transcrit(self, sortie):
        self.terminer("Transcription du fichier terminée", sortie.name)
        os.startfile(sortie)

    def echec_fichier(self, message):
        self.terminer("Une erreur est survenue", "")
        self.afficher_alerte(f"{message}\nTon fichier n'a pas été modifié.")

    # Fin

    def supprimer_wav(self):
        for fichier in (self.son_pc, self.micro):
            try:
                fichier.unlink(missing_ok=True)
            except OSError as e:
                self.afficher_alerte(f"Impossible de supprimer {fichier.name} : {e}")

    def terminer(self, message, nom=None):
        self.tache = None
        self.barre.hide()
        if nom is None:
            nom = self.dossier.name
        poser(self.etat, f"{message}\n{nom}" if nom else message)
        self.actualiser_boutons()

    def echec(self, message):
        # Les WAV restent dans le dossier : rien n'est perdu.
        self.fichier_pret = False
        self.terminer("Une erreur est survenue")
        self.afficher_alerte(
            f"{message}\nLes pistes d'origine (WAV) sont conservées dans le dossier."
        )

    def ouvrir_dossier(self):
        dossier = reglages.lire().dossier_enregistrements()
        dossier.mkdir(exist_ok=True)
        os.startfile(dossier)

    def closeEvent(self, evenement):
        if self.enregistreur is not None:
            QMessageBox.information(
                self,
                TITRE,
                tr("Un enregistrement est en cours. Clique d'abord sur Arrêter."),
            )
            evenement.ignore()
            return
        if self.tache is not None:
            reponse = QMessageBox.question(
                self,
                TITRE,
                tr(
                    "Un traitement est en cours. Quitter quand même ?\n"
                    "Les fichiers déjà créés seront conservés."
                ),
            )
            if reponse != QMessageBox.Yes:
                evenement.ignore()
                return
            if self.tache is not None:
                self.tache.requestInterruption()
                self.tache.wait()
        # Retient l'emplacement de la fenêtre pour le prochain lancement.
        self.reglages.setValue("fenetre/position", self.saveGeometry())
        self.reglages.sync()
        evenement.accept()


def appliquer_theme(application):
    """Style Cybercore, ou l'ancien thème sombre si theme_cyber le demande."""
    if theme_cyber.STYLE_ACTIF == "cyber":
        theme_cyber.appliquer(application)
        return
    application.setStyle("Fusion")
    application.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    palette = application.palette()
    for role, couleur in (
        (QPalette.Window, "#1e2029"),
        (QPalette.Base, "#2b2e3a"),
        (QPalette.Button, "#343847"),
        (QPalette.WindowText, "#e6e8ef"),
        (QPalette.Text, "#e6e8ef"),
        (QPalette.ButtonText, "#e6e8ef"),
        (QPalette.Accent, "#7c9cff"),
        (QPalette.Highlight, "#3d63dd"),
    ):
        for groupe in (QPalette.Active, QPalette.Inactive):
            palette.setColor(groupe, role, QColor(couleur))
    application.setPalette(palette)
    application.setStyleSheet(STYLE)


def signaler_erreur(type_, valeur, trace):
    traceback.print_exception(type_, valeur, trace)
    if QApplication.activeModalWidget() is not None:
        return  # une erreur répétée ne doit pas empiler les fenêtres
    QMessageBox.critical(None, TITRE, tr(f"Erreur inattendue : {valeur}"))


def main():
    # Sans cela, la barre des tâches afficherait l'icône de Python.
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Autofill")
    application = QApplication(sys.argv)
    application.setWindowIcon(QIcon(str(RACINE / "autofill.ico")))
    theme_cyber.STYLE_ACTIF = "cyber" if reglages.lire().theme == "webcore" else "classique"
    appliquer_theme(application)
    sys.excepthook = signaler_erreur
    fenetre = Fenetre()
    position = fenetre.reglages.value("fenetre/position")
    if position is not None:
        fenetre.restoreGeometry(position)  # Qt la ramène sur un écran visible si besoin
    fenetre.show()
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
