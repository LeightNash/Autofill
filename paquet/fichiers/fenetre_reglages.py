"""Écran « Réglages », affiché dans la fenêtre principale à la place de son contenu."""

from importlib.util import find_spec
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import theme_cyber
import voix
from composants import ChoixColle, Interrupteur, ligne
from langue import poser, tr
from reglages import DOSSIER_PAR_DEFAUT, THEMES, Reglages


def options_installees():
    """Noms des options présentes. Elles sont décrites dans installation\\options.ps1."""
    options = (
        ("Transcription", find_spec("faster_whisper") is not None),
        ("Carte NVIDIA", find_spec("nvidia") is not None),
        ("Séparation des voix", voix.modele_present()),
    )
    return [nom for nom, presente in options if presente]


def section(texte):
    etiquette = poser(QLabel(), texte)
    etiquette.setObjectName("titre")
    return etiquette


def petit_bouton(texte):
    bouton = poser(QPushButton(), texte)
    bouton.setObjectName("petit")
    return bouton


class PageReglages(QWidget):
    """Rien n'est écrit ici : la fenêtre principale lit `reglages()` pour enregistrer."""

    def __init__(self, reglages, parent=None):
        super().__init__(parent)
        self.dossier = reglages.dossier

        themes = [(code, f"Thème {n}") for n, code in enumerate(THEMES, 1)]
        self.theme = ChoixColle(themes, reglages.theme, "Thème")
        self.note_theme = poser(
            QLabel(), "Le nouveau thème s'affichera au prochain lancement d'Autofill."
        )
        self.note_theme.setObjectName("etat")
        self.note_theme.setWordWrap(True)
        for bouton in self.theme.boutons.values():
            bouton.toggled.connect(self.montrer_note_theme)
        self.montrer_note_theme()
        self.images = ChoixColle(
            ((30, "30"), (60, "60")), reglages.images_par_seconde, "Images par seconde"
        )
        self.qualite = ChoixColle(
            (("leger", "Léger"), ("normal", "Normal"), ("haute", "Haute")),
            reglages.qualite,
            "Qualité vidéo",
        )
        self.souris = Interrupteur("Souris visible dans la vidéo", reglages.souris)
        self.apercu = Interrupteur("Aperçu après une capture", reglages.apercu)
        self.transcription = ChoixColle(
            (("demander", "Demander"), ("toujours", "Toujours"), ("jamais", "Jamais")),
            reglages.transcription,
            "Après l'appel",
        )
        self.langue = ChoixColle(
            (("fr", "Français"), ("en", "Anglais")), reglages.transcription_langue, "Langue"
        )
        self.participants = QSpinBox()
        self.participants.setRange(2, 20)
        self.participants.setValue(reglages.transcription_participants)
        poser(self.participants, "Participants, vous compris", "setAccessibleName")

        # Le nom du dossier seulement, le chemin complet au survol.
        self.nom_dossier = QLabel()
        self.nom_dossier.setObjectName("etat")
        self.nom_dossier.setTextFormat(Qt.PlainText)
        self.montrer_dossier(reglages.dossier_enregistrements())
        self.changer = petit_bouton("Changer de dossier")
        self.changer.clicked.connect(self.choisir_dossier)

        # L'ajout se fait dans l'installateur, une fois Autofill fermé.
        options = QLabel(
            ", ".join(tr(o) for o in options_installees()) or tr("Aucune option")
        )
        options.setObjectName("etat")
        options.setWordWrap(True)
        self.options = options
        self.ajouter = petit_bouton("Ajouter une option")

        contenu = QWidget()
        colonne = QVBoxLayout(contenu)
        colonne.setContentsMargins(28, 22, 28, 12)
        colonne.setSpacing(12)
        if theme_cyber.STYLE_ACTIF == "cyber":
            colonne.addWidget(theme_cyber.TitreGlitch())
        colonne.addWidget(section("Réglages"))
        colonne.addWidget(ligne("Thème", self.theme))
        colonne.addWidget(self.note_theme)
        colonne.addWidget(ligne("Images par seconde", self.images))
        colonne.addWidget(ligne("Qualité vidéo", self.qualite))
        colonne.addWidget(ligne("Souris visible dans la vidéo", self.souris))
        colonne.addWidget(ligne("Aperçu après une capture", self.apercu))
        colonne.addWidget(section("Transcription"))
        colonne.addWidget(ligne("Après l'appel", self.transcription))
        # Sans la question, la langue et le nombre de personnes se règlent ici.
        self.lignes_toujours = [
            ligne("Langue", self.langue),
            ligne("Participants, vous compris", self.participants),
        ]
        for rangee in self.lignes_toujours:
            colonne.addWidget(rangee)
        colonne.addWidget(section("Dossier et options"))
        for texte, bouton in ((self.nom_dossier, self.changer), (options, self.ajouter)):
            rangee = QHBoxLayout()
            rangee.setSpacing(12)
            rangee.addWidget(texte, 1)
            rangee.addWidget(bouton)
            colonne.addLayout(rangee)
        colonne.addStretch()

        # Trop haut pour l'écran, le contenu défile. Les deux boutons restent en bas.
        self.defilement = QScrollArea()
        self.defilement.setObjectName("defilement")
        self.defilement.setFrameShape(QFrame.NoFrame)
        self.defilement.setFocusPolicy(Qt.NoFocus)
        self.defilement.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.defilement.setWidgetResizable(True)
        self.defilement.setWidget(contenu)
        contenu.setAutoFillBackground(False)
        self.defilement.viewport().setAutoFillBackground(False)

        self.annuler = poser(QPushButton(), "Annuler")
        self.enregistrer = poser(QPushButton(), "Enregistrer les réglages")
        self.enregistrer.setObjectName("principal")
        self.boutons = QHBoxLayout()
        self.boutons.setContentsMargins(28, 0, 28, 16)
        self.boutons.setSpacing(12)
        self.boutons.addWidget(self.annuler, 1)
        self.boutons.addWidget(self.enregistrer, 3)

        # Ce que la fenêtre principale affiche : un travail peut finir pendant ce temps.
        self.messages = QWidget()
        lignes = QVBoxLayout(self.messages)
        lignes.setContentsMargins(28, 0, 28, 0)
        self.etat = QLabel(alignment=Qt.AlignCenter)
        self.etat.setObjectName("etat")
        self.alertes = []
        for etiquette in (self.etat, QLabel(), QLabel()):
            if etiquette is not self.etat:
                etiquette.setObjectName("alerte")
                self.alertes.append(etiquette)
            etiquette.setWordWrap(True)
            etiquette.hide()
            lignes.addWidget(etiquette)
        self.messages.hide()

        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(8)
        page.addWidget(self.defilement, 1)
        page.addWidget(self.messages)
        page.addLayout(self.boutons)
        self.principal = self.enregistrer

        toujours = self.transcription.boutons["toujours"]
        toujours.toggled.connect(self.montrer_toujours)
        self.montrer_toujours(toujours.isChecked())

    def hauteur_voulue(self, largeur):
        """Hauteur pour tout voir sans défiler."""
        contenu = self.defilement.widget()
        contenu.ensurePolished()
        disposition = contenu.layout()
        disposition.activate()
        if disposition.hasHeightForWidth():
            hauteur = disposition.totalHeightForWidth(largeur)
        else:
            hauteur = disposition.totalSizeHint().height()
        if not self.messages.isHidden():
            hauteur += 8 + self.messages.sizeHint().height()
        return hauteur + 8 + self.boutons.totalSizeHint().height()

    def montrer_messages(self, etat, *alertes):
        """Textes en français, vides s'il n'y en a pas."""
        for etiquette, texte in zip((self.etat, *self.alertes), (etat, *alertes)):
            poser(etiquette, texte)
            etiquette.setVisible(bool(texte))
        self.messages.setVisible(any((etat, *alertes)))

    def montrer_note_theme(self):
        choisi = THEMES[self.theme.valeur()] if self.theme.groupe.checkedButton() else None
        self.note_theme.setVisible(
            choisi is not None and choisi != theme_cyber.STYLE_ACTIF
        )

    def montrer_toujours(self, visible):
        for element in self.lignes_toujours:
            element.setVisible(visible)

    def montrer_dossier(self, chemin):
        self.chemin = chemin
        nom = chemin.name or str(chemin)
        self.nom_dossier.ensurePolished()
        self.nom_dossier.setText(
            self.nom_dossier.fontMetrics().elidedText(nom, Qt.ElideMiddle, 180)
        )
        self.nom_dossier.setToolTip(str(chemin))
        self.nom_dossier.setAccessibleName(str(chemin))

    def choisir_dossier(self):
        choisi = QFileDialog.getExistingDirectory(
            self, tr("Choisir le dossier d'enregistrement"), str(self.chemin)
        )
        if not choisi:
            return
        chemin = Path(choisi)
        # Le dossier habituel n'est pas noté : il suit l'application si on la déplace.
        self.dossier = "" if chemin == DOSSIER_PAR_DEFAUT else str(chemin)
        self.montrer_dossier(chemin)

    def reglages(self):
        return Reglages(
            images_par_seconde=self.images.valeur(),
            qualite=self.qualite.valeur(),
            souris=self.souris.isChecked(),
            dossier=self.dossier,
            transcription=self.transcription.valeur(),
            transcription_langue=self.langue.valeur(),
            transcription_participants=self.participants.value(),
            apercu=self.apercu.isChecked(),
            theme=self.theme.valeur(),
        )
