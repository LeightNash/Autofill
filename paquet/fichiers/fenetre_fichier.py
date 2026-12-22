"""Fenêtre « Transcrire un fichier » : un MP3, un MP4... déjà présent sur le PC."""

from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
)

import reglages
import voix
from langue import poser, tr

# Proposés en premier. FFmpeg en lit d'autres, avec « Tous les fichiers ».
EXTENSIONS = "mp3 mp4 m4a wav mkv mov webm ogg opus flac aac wma avi".split()


def fichier_depose(donnees):
    """Le fichier glissé depuis l'Explorateur, ou None si ce n'est pas un fichier seul."""
    chemins = [Path(u.toLocalFile()) for u in donnees.urls() if u.isLocalFile()]
    if len(chemins) == 1 and chemins[0].is_file():
        return chemins[0]
    return None


class FenetreFichier(QDialog):
    def __init__(self, parent=None, fichier=None):
        super().__init__(parent)
        poser(self, "Transcrire un fichier", "setWindowTitle")
        self.setAcceptDrops(True)
        self.fichier = None

        self.depot = poser(QLabel(alignment=Qt.AlignCenter), "Glisse un fichier MP3 ou MP4 ici")
        self.depot.setObjectName("depot")
        self.depot.setTextFormat(Qt.PlainText)  # un nom de fichier n'est pas du HTML
        self.depot.setWordWrap(True)
        self.depot.setMinimumWidth(420)
        self.depot.setMinimumHeight(110)
        parcourir = poser(QPushButton(), "Parcourir...")
        parcourir.setAutoDefault(False)
        parcourir.clicked.connect(self.parcourir)

        choix = reglages.lire()
        self.francais = poser(QRadioButton(), "Français")
        self.anglais = poser(QRadioButton(), "Anglais")
        langues = QHBoxLayout()
        langues.setSpacing(18)
        groupe = QButtonGroup(self)
        for bouton in (self.francais, self.anglais):
            groupe.addButton(bouton)
            langues.addWidget(bouton)
        langues.addStretch()
        (self.anglais if choix.transcription_langue == "en" else self.francais).setChecked(True)

        self.personnes = QSpinBox()
        self.personnes.setRange(1, 20)
        self.note = poser(
            QLabel(),
            "La séparation des voix n'est pas installée : le texte ne dira pas qui "
            "parle. Pour l'ajouter : Réglages (⚙), « Ajouter une option ».",
        )
        self.note.setObjectName("etat")
        self.note.setWordWrap(True)
        self.note.setFixedWidth(420)
        self.note.hide()
        self.personnes.valueChanged.connect(
            lambda n: self.note.setVisible(n > 1 and not voix.modele_present())
        )
        grille = QGridLayout()
        grille.setHorizontalSpacing(24)
        grille.setVerticalSpacing(14)
        grille.addWidget(poser(QLabel(), "Langue"), 0, 0)
        grille.addLayout(langues, 0, 1)
        grille.addWidget(poser(QLabel(), "Personnes qui parlent"), 1, 0)
        grille.addWidget(self.personnes, 1, 1, Qt.AlignLeft)

        self.valider = poser(QPushButton(), "Transcrire")
        self.valider.setObjectName("principal")
        self.valider.setDefault(True)
        self.valider.setEnabled(False)
        self.valider.clicked.connect(self.accept)
        annuler = poser(QPushButton(), "Annuler")
        annuler.setAutoDefault(False)
        annuler.clicked.connect(self.reject)
        boutons = QHBoxLayout()
        boutons.addStretch()
        boutons.addWidget(annuler)
        boutons.addWidget(self.valider)

        page = QVBoxLayout(self)
        page.setSizeConstraint(QLayout.SetFixedSize)  # s'adapte quand la note apparaît
        page.setContentsMargins(24, 24, 24, 24)
        page.setSpacing(16)
        page.addWidget(self.depot)
        page.addWidget(parcourir)
        page.addLayout(grille)
        page.addWidget(self.note)
        page.addLayout(boutons)
        if fichier is not None:
            self.choisir(fichier)

    def choisir(self, fichier):
        self.fichier = Path(fichier)
        # Le nom n'est pas traduit, même s'il ressemble à un texte de l'application.
        self.depot.setProperty("fr_setText", None)
        # Un nom sans espace ne passe pas à la ligne : on permet la coupure partout.
        self.depot.setText("\u200b".join(self.fichier.name))
        self.depot.setToolTip(str(self.fichier))
        self.valider.setEnabled(True)
        self.valider.setFocus()

    def parcourir(self):
        depart = (
            self.fichier.parent
            if self.fichier
            else QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        )
        motifs = " ".join(f"*.{e}" for e in EXTENSIONS)
        choisi, _ = QFileDialog.getOpenFileName(
            self,
            tr("Choisir un fichier à transcrire"),
            str(depart),
            f"{tr('Audio et vidéo')} ({motifs});;{tr('Tous les fichiers')} (*)",
        )
        if choisi:
            self.choisir(choisi)

    def dragEnterEvent(self, evenement):
        if fichier_depose(evenement.mimeData()):
            evenement.acceptProposedAction()

    def dropEvent(self, evenement):
        if fichier := fichier_depose(evenement.mimeData()):
            evenement.acceptProposedAction()
            self.choisir(fichier)

    def langue(self):
        return "en" if self.anglais.isChecked() else "fr"
