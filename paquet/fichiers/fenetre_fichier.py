"""Écran « Transcrire un fichier », affiché dans la fenêtre principale."""

from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import composants
import reglages
import theme_cyber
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


class PageFichier(QWidget):
    """Choix du fichier. La fenêtre principale branche `annuler` et `principal`.

    Sans la transcription, l'écran propose seulement de l'ajouter.
    """

    def __init__(self, installee=True, fichier=None):
        super().__init__()
        self.installee = installee
        self.fichier = None

        page = QVBoxLayout(self)
        page.setContentsMargins(28, 14, 28, 16)
        page.setSpacing(12)
        if theme_cyber.STYLE_ACTIF == "cyber":
            page.addWidget(theme_cyber.TitreGlitch())
        titre = poser(QLabel(), "Transcrire un fichier")
        titre.setObjectName("titre")
        page.addWidget(titre)

        self.annuler = poser(QPushButton(), "Annuler")
        self.annuler.setMinimumWidth(116)
        self.principal = poser(
            QPushButton(), "Transcrire le fichier" if installee else "Ajouter la transcription"
        )
        self.principal.setObjectName("principal")
        if installee:
            self._composer(page)
        else:
            question = poser(
                QLabel(), "La transcription n'est pas installée. Veux-tu l'ajouter ?"
            )
            question.setWordWrap(True)
            page.addWidget(question)
        page.addStretch()
        boutons = QHBoxLayout()
        boutons.setSpacing(12)
        boutons.addWidget(self.annuler)
        boutons.addWidget(self.principal, 1)
        page.addLayout(boutons)
        if installee and fichier is not None:
            self.choisir(fichier)

    def _composer(self, page):
        depot = QFrame()
        depot.setObjectName("depot")
        depot.setMinimumHeight(150)
        depot.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        icone = QLabel(alignment=Qt.AlignCenter)
        icone.setPixmap(
            composants.icone("fichier", theme_cyber.couleur("texte")).pixmap(32, 32)
        )
        self.nom = poser(QLabel(alignment=Qt.AlignCenter), "Glisse un fichier MP3 ou MP4 ici")
        self.nom.setTextFormat(Qt.PlainText)  # un nom de fichier n'est pas du HTML
        self.nom.setWordWrap(True)
        self.parcourir_bouton = poser(QPushButton(), "Choisir un fichier")
        self.parcourir_bouton.clicked.connect(self.parcourir)
        dans = QVBoxLayout(depot)
        dans.setSpacing(8)
        dans.addStretch()
        dans.addWidget(icone)
        dans.addWidget(self.nom)
        dans.addWidget(self.parcourir_bouton, 0, Qt.AlignCenter)
        dans.addStretch()

        choix = reglages.lire()
        self.langue = composants.ChoixColle(
            (("fr", "Français"), ("en", "Anglais")), choix.transcription_langue, "Langue"
        )
        self.personnes = QSpinBox()
        self.personnes.setRange(1, 20)
        poser(self.personnes, "Personnes qui parlent", "setAccessibleName")
        self.note = poser(
            QLabel(),
            "La séparation des voix n'est pas installée : le texte ne dira pas qui "
            "parle. Pour l'ajouter : Réglages, puis Ajouter une option.",
        )
        self.note.setObjectName("etat")
        self.note.setWordWrap(True)
        self.note.hide()
        self.personnes.valueChanged.connect(
            lambda n: self.note.setVisible(n > 1 and not voix.modele_present())
        )
        page.addWidget(depot)
        page.addWidget(composants.ligne("Langue", self.langue))
        page.addWidget(composants.ligne("Personnes qui parlent", self.personnes))
        page.addWidget(self.note)
        self.principal.setEnabled(False)

    def hauteur_voulue(self, largeur):
        self.ensurePolished()
        disposition = self.layout()
        disposition.activate()
        if disposition.hasHeightForWidth():
            return disposition.totalHeightForWidth(largeur)
        return disposition.totalSizeHint().height()

    def choisir(self, fichier):
        self.fichier = Path(fichier)
        # Le nom n'est pas traduit, même s'il ressemble à un texte de l'application.
        self.nom.setProperty("fr_setText", None)
        # Un nom sans espace ne passe pas à la ligne : on permet la coupure partout.
        self.nom.setText("\u200b".join(self.fichier.name))
        self.nom.setToolTip(str(self.fichier))
        self.principal.setEnabled(True)
        self.principal.setFocus()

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
