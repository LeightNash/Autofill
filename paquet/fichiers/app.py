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

from PySide6.QtCore import QProcess, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import composants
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
from langue import changer_langue, langue_actuelle, poser, tr
from montage import ErreurMontage, creer_mp3, creer_mp4, extraire_son

TITRE = "Autofill"
# Refus affichés dans la fenêtre : ils s'effacent quand le travail est fini.
OCCUPE = "Un enregistrement ou un traitement est en cours. Réessaie quand il sera fini."
ARRETER_AVANT = "Un enregistrement est en cours. Clique d'abord sur Arrêter."

STYLE = """
QWidget { font-family: 'Segoe UI'; font-size: 14px; }
QLabel#duree { font-size: 54px; font-weight: 600; }
QLabel#titre { font-size: 17px; font-weight: 600; }
QLabel#etat { color: #a3a8b8; }
QLabel#alerte { background: #4a3413; color: #ffd48a; border-radius: 6px; padding: 10px; }
QWidget#centre QLabel#alerte { padding: 0 6px; }
QFrame#depot { background: #2b2e3a; border: 2px dashed #7c9cff; border-radius: 6px; }
QFrame#palette { background: #14151b; }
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
QProgressBar#avancement { max-height: 8px; min-height: 8px; }
QMenu::item { padding: 11px 18px; }
QMenu::item:selected { background: #3d63dd; }
QPushButton#petit { padding: 5px 12px; }
QPushButton#petit:focus { padding: 3px 10px; }
QScrollArea#defilement { background: transparent; border: none; }
QScrollArea#defilement QScrollBar:vertical {
    background: transparent; border: none; width: 8px; margin: 0;
}
QScrollArea#defilement QScrollBar::handle:vertical {
    background: #434859; border-radius: 4px; min-height: 30px;
}
QScrollArea#defilement QScrollBar::add-line, QScrollArea#defilement QScrollBar::sub-line {
    height: 0;
}
QScrollArea#defilement QScrollBar::add-page, QScrollArea#defilement QScrollBar::sub-page {
    background: transparent;
}
QPushButton#entete { padding: 0; font-size: 12px; }
QFrame#colle { background: #343847; border: none; border-radius: 6px; }
QPushButton#segment { background: transparent; border: 2px solid transparent; padding: 4px 12px; }
QPushButton#segment:checked { background: #3d63dd; }
QPushButton#segment:focus { border-color: #7c9cff; padding: 4px 12px; }
QPushButton#segment:checked:focus { border-color: #ffffff; }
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


class LectureAppareils(QThread):
    """Lit les noms des périphériques par défaut sans bloquer la fenêtre."""

    lus = Signal(object, float)  # noms, durée de la lecture en secondes

    def run(self):
        try:
            import pyaudiowpatch  # noqa: F401  hors du chronomètre

            depart = time.perf_counter()
            noms = noms_par_defaut()
            self.lus.emit(noms, time.perf_counter() - depart)
            # Chargé d'avance : le premier enregistrement démarre sans attendre.
            import numpy  # noqa: F401
        except Exception:
            traceback.print_exc()


class QuestionTranscription(QWidget):
    """Faut-il transcrire, dans quelle langue et pour combien de personnes ?"""

    def __init__(self):
        super().__init__()
        self.langue = composants.ChoixColle(
            (("fr", "Français"), ("en", "Anglais")), "fr", "Langue"
        )
        self.participants = QSpinBox()
        self.participants.setRange(2, 20)
        poser(self.participants, "Participants, vous compris", "setAccessibleName")
        self.note = poser(
            QLabel(),
            "Le modèle de reconnaissance des voix n'est pas installé. Toutes les "
            "autres personnes seront notées « Intervenant 1 ». Pour l'installer : "
            "Réglages, « Ajouter une option ».",
        )
        self.note.setObjectName("etat")
        self.note.setWordWrap(True)
        self.note.hide()  # sinon elle compte dans la hauteur de la fenêtre au départ
        self.participants.valueChanged.connect(
            lambda n: self.note.setVisible(n > 2 and not voix.modele_present())
        )
        self.oui = poser(QPushButton(), "Transcrire l'enregistrement")
        self.oui.setObjectName("principal")
        self.non = QPushButton()

        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(12)
        page.addWidget(composants.ligne("Langue", self.langue))
        page.addWidget(composants.ligne("Participants, vous compris", self.participants))
        page.addWidget(self.note)
        page.addStretch()  # les deux boutons prennent la place des boutons d'enregistrement
        page.addWidget(self.oui)
        page.addWidget(self.non)

    def preparer(self, video):
        """Remet les choix de départ avant de poser la question."""
        self.langue.boutons["fr"].setChecked(True)
        self.participants.setValue(2)
        self.garder("MP4" if video else "MP3")

    def garder(self, format_):
        poser(self.non, f"Garder seulement le {format_}")

    def reponse(self):
        return (self.langue.valeur(), self.participants.value())


class Fenetre(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(TITRE)
        self.enregistreur = None
        self.ecran = None
        self.tache = None
        self.choix_appareils = {}
        self.reponse = None
        self.fichier_pret = False
        self.hauteur_avant = None  # taille à retrouver en quittant un autre écran
        self.hauteur_courte = None  # taille à retrouver quand un long message s'efface
        self.reglages = reglages.ouvrir_reglages()
        changer_langue(self.reglages.value("langue", "fr"))

        self.duree = QLabel("00:00:00", alignment=Qt.AlignCenter)
        self.duree.setObjectName("duree")
        # Vide au repos : la place des messages est réservée plus bas.
        self.etat = QLabel(alignment=Qt.AlignCenter)
        self.etat.setObjectName("etat")
        self.etat.setWordWrap(True)
        self.dire("")
        self.alerte = QLabel()
        self.alerte.setObjectName("alerte")
        self.alerte.setWordWrap(True)
        self.alerte.hide()
        # À part de l'alerte, que la surveillance de l'écran efface toute seule.
        self.avis = QLabel()
        self.avis.setObjectName("alerte")
        self.avis.setWordWrap(True)
        self.avis.hide()

        self.niveaux = []
        grille = QGridLayout()
        grille.setHorizontalSpacing(14)
        grille.setVerticalSpacing(4)
        self.appareils = []  # noms des périphériques, son du PC puis micro
        self.boutons_source = []
        for n, nom in enumerate(("Son du PC", "Micro")):
            ligne = 2 * n
            barre = QProgressBar(textVisible=False, maximum=100)
            barre.setObjectName("niveau")
            grille.addWidget(poser(QLabel(), nom), ligne, 0)
            grille.addWidget(barre, ligne, 1)
            self.niveaux.append(barre)
            bouton = composants.Interrupteur(nom)
            poser(bouton, "Coupe ou remet ce son dans l'enregistrement.", "setToolTip")
            bouton.toggled.connect(lambda actif, n=n: self.couper_source(n, not actif))
            grille.addWidget(bouton, ligne, 2)
            self.boutons_source.append(bouton)
            appareil = poser(QLabel(), "Recherche du périphérique")
            appareil.setObjectName("etat")
            appareil.setWordWrap(True)
            grille.addWidget(appareil, ligne + 1, 0, 1, 3)
            self.appareils.append(appareil)

        self.bouton_audio = poser(QPushButton(), "Enregistrer l'audio (MP3)")
        self.bouton_audio.setObjectName("principal")
        self.bouton_video = poser(QPushButton(), "Enregistrer avec l'écran (MP4)")
        self.bouton_arreter = poser(QPushButton(), "Arrêter l'enregistrement")
        self.bouton_arreter.setObjectName("arreter")
        self.bouton_arreter.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.bouton_dossier = poser(QPushButton(), "Ouvrir le dossier")
        poser(self.bouton_dossier, "Ouvrir le dossier des enregistrements", "setToolTip")
        self.bouton_fichier = poser(QPushButton(), "Transcrire un fichier")
        poser(
            self.bouton_fichier,
            "MP3, MP4 : choisis un fichier, ou glisse-le dans cette fenêtre.",
            "setToolTip",
        )
        self.bouton_fichier.clicked.connect(lambda: self.transcrire_fichier())
        self.setAcceptDrops(True)
        self.bouton_audio.clicked.connect(lambda: self.demarrer())
        self.bouton_video.clicked.connect(self.choisir_ecran)
        self.bouton_arreter.clicked.connect(self.arreter)
        self.bouton_dossier.clicked.connect(self.ouvrir_dossier)

        self.barre = QProgressBar(maximum=1000, textVisible=False)
        self.barre.setObjectName("avancement")
        self.pourcent = QLabel("0 %", alignment=Qt.AlignRight | Qt.AlignVCenter)
        self.pourcent.setObjectName("etat")
        self.barre.valueChanged.connect(lambda v: self.pourcent.setText(f"{v // 10} %"))
        self.avancement = QWidget()
        rangee = QHBoxLayout(self.avancement)
        rangee.setContentsMargins(0, 0, 0, 0)
        rangee.setSpacing(10)
        rangee.addWidget(self.barre, 1)
        rangee.addWidget(self.pourcent)
        self.avancement.hide()

        # Thème 2, polices plus hautes : marges serrées pour tenir sur un écran de 768 px.
        serre = theme_cyber.STYLE_ACTIF == "cyber"
        ecart = 8 if serre else 12
        page = QVBoxLayout()
        page.setContentsMargins(28, 12 if serre else 22, 28, 6 if serre else 16)
        page.setSpacing(ecart)
        boutons_entete = []
        self.boutons_langue = {}
        groupe = QButtonGroup(self)
        for code, nom in (("fr", "Français"), ("en", "English")):
            bouton = QPushButton(code.upper(), checkable=True, toolTip=nom)
            bouton.setObjectName("entete")
            bouton.setChecked(code == langue_actuelle())
            bouton.clicked.connect(lambda _=False, c=code: self.choisir_langue(c))
            groupe.addButton(bouton)
            boutons_entete.append(bouton)
            self.boutons_langue[code] = bouton
        self.bouton_reglages = QPushButton()
        self.bouton_reglages.setObjectName("entete")
        couleur = "#ffffff" if theme_cyber.STYLE_ACTIF == "cyber" else "#e6e8ef"
        self.bouton_reglages.setIcon(composants.icone_reglages(couleur))
        self.bouton_reglages.setIconSize(QSize(20, 20))
        poser(self.bouton_reglages, "Réglages", "setToolTip")
        poser(self.bouton_reglages, "Réglages", "setAccessibleName")
        self.bouton_reglages.clicked.connect(self.ouvrir_reglages)
        boutons_entete.append(self.bouton_reglages)
        for bouton in boutons_entete:
            bouton.setFixedSize(36, 32)
        self.titre_enregistrement = titre("Enregistrement")
        if theme_cyber.STYLE_ACTIF == "cyber":
            page.addLayout(theme_cyber.entete_logo(boutons_entete))
            page.addWidget(self.titre_enregistrement)
        else:
            entete = QHBoxLayout()
            entete.setSpacing(4)
            entete.addWidget(self.titre_enregistrement)
            entete.addStretch()
            for bouton in boutons_entete:
                entete.addWidget(bouton)
            page.addLayout(entete)
        page.addWidget(self.duree)
        # « Arrêter » prend exactement la place des deux boutons d'enregistrement.
        repos = QWidget()
        boutons_repos = QVBoxLayout(repos)
        boutons_repos.setContentsMargins(0, 0, 0, 0)
        boutons_repos.setSpacing(ecart)
        boutons_repos.addWidget(self.bouton_audio)
        boutons_repos.addWidget(self.bouton_video)
        self.commandes = QStackedWidget()
        self.commandes.addWidget(repos)
        self.commandes.addWidget(self.bouton_arreter)
        # La question de transcription prend la place des sources et des boutons.
        sources = QWidget()
        page_sources = QVBoxLayout(sources)
        page_sources.setContentsMargins(0, 0, 0, 0)
        page_sources.setSpacing(ecart)
        page_sources.addLayout(grille)
        page_sources.addWidget(self.commandes)
        self.question = QuestionTranscription()
        self.question.oui.clicked.connect(lambda: self.repondre(self.question.reponse()))
        self.question.non.clicked.connect(lambda: self.repondre(False))
        # Ces boutons prennent la place les uns des autres, sous la souris.
        self.garde = composants.GardeDoubleClic(
            self,
            (
                self.bouton_audio,
                self.bouton_video,
                self.bouton_arreter,
                self.question.oui,
                self.question.non,
            ),
        )
        self.milieu = QStackedWidget()
        self.milieu.addWidget(sources)
        self.milieu.addWidget(self.question)
        page.addWidget(self.milieu)
        # Côte à côte : la fenêtre doit tenir sur l'écran d'un portable.
        ligne_fichiers = QHBoxLayout()
        ligne_fichiers.setSpacing(12)
        ligne_fichiers.addWidget(self.bouton_fichier, 1)
        ligne_fichiers.addWidget(self.bouton_dossier, 1)
        # Les messages viennent sous les boutons : rien ne bouge au-dessus d'eux.
        bas = QVBoxLayout()
        bas.setSpacing(4)
        bas.addLayout(ligne_fichiers)
        hauteur = composants.deux_lignes(self.etat) + 4  # le cadre de l'alerte
        # La barre tient avec une ligne d'état dans la même place.
        self.avancement.setFixedHeight(composants.deux_lignes(self.etat) // 2)
        self.pourcent.setFixedWidth(self.etat.fontMetrics().horizontalAdvance("100 %") + 2)
        # Après un changement de thème, dans la même place que les messages.
        self.bouton_relancer = poser(QPushButton(), "Relancer pour changer de thème")
        self.bouton_relancer.setObjectName("petit")
        self.bouton_relancer.clicked.connect(self.relancer)
        self.bouton_relancer.hide()
        bas.addWidget(
            composants.place_reservee(
                hauteur,
                self.etat,
                self.avancement,
                self.alerte,
                self.avis,
                self.bouton_relancer,
            )
        )
        bas.addWidget(titre("Capture"))
        page.addLayout(bas)
        self.capture = ZoneCapture()
        page.addWidget(self.capture)
        page.addStretch()
        centre = QWidget()
        centre.setObjectName("centre")
        centre.setLayout(page)
        # Un écran à la fois : l'accueil, ou un autre posé à sa place (les réglages).
        self.accueil = centre
        self.pages = QStackedWidget()
        self.pages.addWidget(centre)
        self.setCentralWidget(self.pages)
        self.setMinimumWidth(460)

        self.horloge = QTimer(self, interval=100)
        self.horloge.timeout.connect(self.rafraichir)
        self.actualiser_boutons()
        # Au repos, on suit les changements de casque ou de micro dans Windows.
        self.veille = QTimer(self, interval=3000)
        self.veille.timeout.connect(self.suivre_appareils)
        self.lecture = LectureAppareils(self)
        self.lecture.lus.connect(self.appareils_lus)
        self.affichee = False

    # Affichage

    def paintEvent(self, evenement):
        super().paintEvent(evenement)
        if not self.affichee:  # les périphériques se lisent une fois la fenêtre visible
            self.affichee = True
            self.veille.start()
            QTimer.singleShot(0, self.suivre_appareils)

    def dire(self, message):
        """Affiche le message d'état. Vide, il laisse sa place à l'alerte."""
        poser(self.etat, message)
        self.etat.setVisible(bool(message))
        self.etat.setToolTip("")
        if message and hasattr(self, "bouton_relancer"):
            self.bouton_relancer.hide()
        self.refleter()

    def signaler(self, message):
        """Refus ou erreur isolée, écrit dans la fenêtre à la place d'une boîte."""
        poser(self.avis, message)
        self.avis.show()
        self.bouton_relancer.hide()
        self.refleter()

    def ajuster(self):
        """Un long message agrandit la fenêtre par le bas, au lieu de tasser le reste."""
        if self.pages.currentWidget() is not self.accueil or self.isMaximized():
            return
        disposition = self.accueil.layout()
        disposition.activate()
        base = self.hauteur_courte or self.height()
        besoin = disposition.totalHeightForWidth(self.width())
        hauteur = max(base, min(besoin, self.hauteur_max()))
        self.hauteur_courte = base if hauteur > base else None
        if hauteur != self.height():
            self.resize(self.width(), hauteur)

    def refleter(self):
        """Recopie les messages sur les réglages : ils ne doivent rien cacher."""
        if self.isVisible():  # après la mise à jour de la mise en page
            QTimer.singleShot(0, self, self.ajuster)
        page = self.pages.currentWidget() if hasattr(self, "pages") else None
        if hasattr(page, "montrer_messages"):
            page.montrer_messages(
                *(
                    "" if e.isHidden() else e.property("fr_setText")
                    for e in (self.etat, self.alerte, self.avis)
                )
            )

    def choisir_langue(self, code):
        changer_langue(code)
        self.reglages.setValue("langue", code)
        self.reglages.sync()

    # Écrans

    def montrer_page(self, page):
        """Affiche `page` à la place de l'accueil, sans sortir de l'écran."""
        self.pages.addWidget(page)
        # L'accueil caché n'impose plus sa hauteur : un petit écran peut la réduire.
        self.accueil.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.pages.setCurrentWidget(page)
        if self.tache is not None:
            self.refleter()
        if self.isMaximized():
            return
        self.hauteur_avant, self.haut_avant = self.height(), self.y()
        maximum = self.hauteur_max()
        hauteur = min(max(self.height(), page.hauteur_voulue(self.width())), maximum)
        self.pages.updateGeometry()
        self.layout().activate()
        self.resize(self.width(), hauteur)
        bas = self.screen().availableGeometry().bottom()
        depasse = self.frameGeometry().bottom() - bas
        if hauteur > self.hauteur_avant and depasse > 0:
            self.move(self.x(), max(self.screen().availableGeometry().top(), self.y() - depasse))

    def hauteur_max(self):
        """Hauteur que la fenêtre peut prendre sur cet écran, barre de titre comprise."""
        cadre = self.frameGeometry().height() - self.height()
        return self.screen().availableGeometry().height() - cadre

    def revenir_accueil(self, *_, retour=None):
        page = self.pages.currentWidget()
        if page is self.accueil:
            return
        self.accueil.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.pages.setCurrentWidget(self.accueil)
        self.pages.removeWidget(page)
        page.hide()
        page.deleteLater()
        if self.hauteur_avant is not None:
            self.layout().activate()
            self.resize(self.width(), self.hauteur_avant)
            self.move(self.x(), self.haut_avant)
            self.hauteur_avant = None
        (retour or self.bouton_reglages).setFocus()
        QTimer.singleShot(0, self, self.ajuster)  # un message arrivé entre-temps

    def ouvrir_reglages(self):
        # Permis pendant un traitement, pas pendant un appel ni pendant la question.
        if self.enregistreur is not None or self.milieu.currentWidget() is self.question:
            return
        from fenetre_reglages import PageReglages

        page = PageReglages(reglages.lire())
        page.annuler.clicked.connect(self.revenir_accueil)
        page.enregistrer.clicked.connect(self.enregistrer_reglages)
        page.ajouter.clicked.connect(self.ajouter_option_depuis_reglages)
        self.montrer_page(page)
        page.theme.boutons[page.theme.valeur()].setFocus()

    def enregistrer_reglages(self):
        page = self.pages.currentWidget()
        if page is self.accueil:
            return
        avant = reglages.lire().theme
        reglages.ecrire(page.reglages())
        theme = reglages.lire().theme
        self.revenir_accueil()
        if theme != avant:
            # Le thème se choisit au lancement : on propose de relancer, sur place.
            if reglages.THEMES[theme] == theme_cyber.STYLE_ACTIF:
                self.bouton_relancer.hide()
            elif self.tache is None:  # pas de relance au milieu d'un traitement
                self.dire("")
                self.bouton_relancer.show()

    def ajouter_option_depuis_reglages(self):
        """Garde les réglages changés, mais seulement si l'on accepte de quitter."""
        page = self.pages.currentWidget()
        choix = page.reglages()

        def garder():
            reglages.ecrire(choix)
            self.revenir_accueil()

        self.ajouter_option(garder)

    def ajouter_option(self, accepte=lambda: None):
        """Ferme Autofill et ouvre l'installateur, qui le rouvrira à la fin."""
        if self.tache is not None:
            self.signaler(OCCUPE)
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
        accepte()
        try:
            os.startfile(RACINE / "Ajouter_des_options.bat", arguments="-Relancer")
        except OSError as e:
            self.afficher_alerte(f"L'installateur ne s'est pas ouvert. Détail : {e}")
            return
        self.close()

    def relancer(self):
        QProcess.startDetached(
            sys.executable, [str(RACINE / "app.py"), *sys.argv[1:]], str(RACINE)
        )
        self.close()

    def keyPressEvent(self, evenement):
        """Entrée et Échap sur les réglages et sur la question."""
        entree = evenement.key() in (Qt.Key_Return, Qt.Key_Enter)
        echap = evenement.key() == Qt.Key_Escape
        page = self.pages.currentWidget()
        en_question = page is self.accueil and self.milieu.currentWidget() is self.question
        if not (entree or echap) or (page is self.accueil and not en_question):
            super().keyPressEvent(evenement)
            return
        if evenement.isAutoRepeat():  # une touche maintenue ne répond pas deux fois
            return
        cible = self.focusWidget()
        if entree and isinstance(cible, QPushButton) and not cible.isCheckable():
            cible.click()  # Entrée sur « Annuler » annule
        elif en_question:
            (self.question.oui if entree else self.question.non).click()
        else:
            (page.principal if entree else page.annuler).click()

    def actualiser_boutons(self):
        libre = self.enregistreur is None and self.tache is None
        en_question = self.milieu.currentWidget() is self.question
        if not libre:
            self.bouton_relancer.hide()
        self.bouton_audio.setEnabled(libre)
        self.bouton_video.setEnabled(libre)
        self.bouton_fichier.setEnabled(libre)
        self.bouton_arreter.setEnabled(self.enregistreur is not None)
        en_cours = self.enregistreur is not None
        if self.commandes.currentIndex() != int(en_cours):
            self.commandes.setCurrentIndex(int(en_cours))
            self.garde.armer()
        titre_courant = "Enregistrement en cours" if en_cours else "Enregistrement"
        if en_question:
            titre_courant = "Transcrire cet enregistrement ?"
        poser(self.titre_enregistrement, titre_courant)
        self.bouton_reglages.setEnabled(self.enregistreur is None and not en_question)
        if libre and self.avis.property("fr_setText") in (OCCUPE, ARRETER_AVANT):
            self.avis.hide()
            self.refleter()

    def suivre_appareils(self):
        """Fait lire les périphériques que le prochain enregistrement utilisera."""
        # Jamais pendant un traitement : un autre fil peut être en train de fermer l'audio.
        if self.enregistreur is not None or self.tache is not None:
            return
        if not self.isVisible() or self.isMinimized() or self.lecture.isRunning():
            return
        self.lecture.start()

    def appareils_lus(self, noms, duree):
        # Si Windows est lent à répondre, on l'interroge moins souvent.
        self.veille.setInterval(max(3000, round(duree * 30_000)))
        # Un enregistrement lancé entre-temps affiche déjà ses propres périphériques.
        if self.enregistreur is None and self.tache is None:
            self.afficher_appareils((noms["pc"], noms["micro"]))

    def afficher_appareils(self, noms):
        for etiquette, nom in zip(self.appareils, noms):
            poser(
                etiquette,
                nom.removesuffix(" [Loopback]") if nom else "Aucun périphérique trouvé",
            )

    def couper_source(self, numero, coupe):
        if self.enregistreur is not None:
            self.enregistreur.pistes[numero].coupe = coupe

    def afficher_alerte(self, message):
        poser(self.alerte, message)
        self.alerte.setVisible(bool(message))
        if message:
            self.bouton_relancer.hide()
        self.refleter()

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
        self.avis.hide()
        self.date = datetime.now()
        choix = reglages.lire()
        try:
            self.dossier = nouveau_dossier(choix.dossier_enregistrements(), self.date)
        except OSError as e:
            self.afficher_alerte(f"Impossible de créer le dossier : {e}")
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
        # Le titre et « Arrêter » disent déjà que le son s'enregistre.
        messages = []
        if ecran is not None:
            messages.append(f"Enregistrement de l'écran {ecran.numero} et du son en cours")
        if choix.dossier_introuvable():
            messages.append(
                "Le dossier choisi est introuvable, j'enregistre dans le dossier habituel."
            )
        self.dire("\n".join(messages))
        self.horloge.start()
        self.actualiser_boutons()
        self.bouton_arreter.setFocus()

    def ouvrir_enregistreur(self):
        """Démarre la capture. Ne demande un périphérique que si elle échoue."""
        while True:
            # Jamais deux accès à l'audio en même temps. À refaire à chaque essai : la
            # veille continue pendant que l'on choisit un autre périphérique.
            self.lecture.wait()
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
                    self.afficher_alerte(f"{e}\nAucun périphérique utilisable n'a été trouvé.")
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
        self.dire("Création du MP4" if ecran else "Création du MP3")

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

        # Le fichier se crée pendant que l'on répond à la question.
        self.reponse = self.demander_transcription()
        if self.reponse is None:
            self.question.preparer(ecran is not None)
            self.montrer_question(True)
        self.continuer()

    def demander_transcription(self):
        """(langue, participants), False pour ne pas transcrire, None s'il faut demander."""
        if not transcription_installee():
            return False
        choix = reglages.lire()
        if choix.transcription == "jamais":
            return False
        if choix.transcription == "toujours":
            return (choix.transcription_langue, choix.transcription_participants)
        return None

    def montrer_question(self, visible):
        self.milieu.setCurrentIndex(int(visible))
        self.garde.armer()
        self.actualiser_boutons()
        if visible:
            self.question.oui.setFocus()

    def repondre(self, reponse):
        if self.milieu.currentWidget() is not self.question:
            return  # déjà répondu : un double clic ne lance pas deux transcriptions
        self.reponse = reponse
        self.montrer_question(False)
        self.bouton_dossier.setFocus()
        self.continuer()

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
        if self.milieu.currentWidget() is self.question:
            if (self.dossier / "enregistrement.mp3").exists():
                self.question.garder("MP3")  # le MP4 a échoué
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
        self.dire("Transcription en cours")
        self.barre.setValue(0)
        self.avancement.show()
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
        from fenetre_fichier import fichier_depose

        occupe = self.enregistreur is not None or self.tache is not None
        page = self.pages.currentWidget()
        # Libre, les réglages ne prennent pas de fichier. Occupé, on refuse par un message.
        if not occupe and page is not self.accueil and not getattr(page, "installee", False):
            return
        if fichier_depose(evenement.mimeData()):
            evenement.acceptProposedAction()

    def dropEvent(self, evenement):
        from fenetre_fichier import fichier_depose

        if fichier := fichier_depose(evenement.mimeData()):
            evenement.acceptProposedAction()
            # Après le dépôt, sinon l'Explorateur reste bloqué par notre fenêtre.
            QTimer.singleShot(0, lambda: self.transcrire_fichier(fichier))

    def transcrire_fichier(self, fichier=None):
        """Affiche l'écran « Transcrire un fichier », avec `fichier` s'il est donné."""
        if self.enregistreur is not None or self.tache is not None:
            self.signaler(OCCUPE)
            return
        page = self.pages.currentWidget()
        if page is not self.accueil:
            if fichier is not None and getattr(page, "installee", False):
                page.choisir(fichier)
            return
        from fenetre_fichier import PageFichier

        page = PageFichier(transcription_installee(), fichier)
        retour = self.bouton_fichier
        page.annuler.clicked.connect(lambda: self.revenir_accueil(retour=retour))

        def valider():
            if not page.installee:
                self.ajouter_option(self.revenir_accueil)
                return
            choix = page.fichier, page.langue.valeur(), page.personnes.value()
            self.revenir_accueil(retour=self.bouton_dossier)
            self.lancer_fichier(*choix)

        page.principal.clicked.connect(valider)
        self.montrer_page(page)
        if not page.installee or page.fichier is not None:
            page.principal.setFocus()
        else:
            page.parcourir_bouton.setFocus()

    def lancer_fichier(self, fichier, langue, personnes):
        self.afficher_alerte("")
        self.dire("Transcription du fichier en cours")
        self.barre.setValue(0)
        self.avancement.show()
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
        nom = sortie.name
        if len(nom) > 36:  # un nom très long, sans espace, élargirait la fenêtre
            nom = "\u200b".join(nom)
        self.terminer("Transcription du fichier terminée", nom)
        self.etat.setToolTip(str(sortie))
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
        self.avancement.hide()
        # Après une erreur, il n'y a plus rien à demander.
        self.milieu.setCurrentIndex(0)
        if nom is None:
            nom = self.dossier.name
        self.dire(f"{message}\n{nom}" if nom else message)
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
            self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
            self.signaler(ARRETER_AVANT)
            evenement.ignore()
            return
        # Question en attente et fichier déjà créé : quitter ne perd rien, les WAV restent.
        en_attente = (
            self.milieu.currentWidget() is self.question and self.fichier_pret
        )
        if self.tache is not None and not en_attente:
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
        self.revenir_accueil()  # réglages non enregistrés : oubliés
        self.veille.stop()
        self.lecture.wait()  # une lecture en cours se termine avant la fermeture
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
    for fenetre in QApplication.topLevelWidgets():
        if isinstance(fenetre, Fenetre) and fenetre.isVisible():
            fenetre.signaler(f"Erreur inattendue : {valeur}")
            return
    # Sans fenêtre pour l'écrire, au démarrage par exemple, il reste la boîte.
    if QApplication.activeModalWidget() is not None:
        return  # une erreur répétée ne doit pas empiler les fenêtres
    QMessageBox.critical(None, TITRE, tr(f"Erreur inattendue : {valeur}"))


def main():
    # Sans cela, la barre des tâches afficherait l'icône de Python.
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Autofill")
    application = QApplication(sys.argv)
    application.setWindowIcon(QIcon(str(RACINE / "autofill.ico")))
    theme_cyber.STYLE_ACTIF = reglages.THEMES[reglages.lire().theme]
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
