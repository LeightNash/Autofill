"""Petite fenêtre « Réglages », ouverte par le bouton rouage."""

from importlib.util import find_spec
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import voix
from langue import poser, tr
from reglages import DOSSIER_PAR_DEFAUT, Reglages

OUI_NON = ((True, "Oui"), (False, "Non"))


def options_installees():
    """Noms des options présentes. Elles sont décrites dans installation\\options.ps1."""
    options = (
        ("Transcription", find_spec("faster_whisper") is not None),
        ("Carte NVIDIA", find_spec("nvidia") is not None),
        ("Séparation des voix", voix.modele_present()),
    )
    return [nom for nom, presente in options if presente]


class Choix(QWidget):
    """Une rangée de boutons ronds, dont un seul est coché."""

    def __init__(self, options, valeur):
        super().__init__()
        self.groupe = QButtonGroup(self)
        self.boutons = {}
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(0, 0, 0, 0)
        ligne.setSpacing(16)
        for code, nom in options:
            bouton = poser(QRadioButton(), nom)
            bouton.setChecked(code == valeur)
            self.groupe.addButton(bouton)
            self.boutons[code] = bouton
            ligne.addWidget(bouton)
        ligne.addStretch()

    def valeur(self):
        return next(code for code, b in self.boutons.items() if b.isChecked())


class FenetreReglages(QDialog):
    def __init__(self, reglages, parent=None):
        super().__init__(parent)
        poser(self, "Réglages", "setWindowTitle")
        self.dossier = reglages.dossier

        self.images = Choix(((30, "30"), (60, "60")), reglages.images_par_seconde)
        self.qualite = Choix(
            (("leger", "Léger"), ("normal", "Normal"), ("haute", "Haute")),
            reglages.qualite,
        )
        self.souris = Choix(OUI_NON, reglages.souris)
        self.transcription = Choix(
            (("demander", "Demander"), ("toujours", "Toujours"), ("jamais", "Jamais")),
            reglages.transcription,
        )
        self.langue = Choix(
            (("fr", "Français"), ("en", "Anglais")), reglages.transcription_langue
        )
        self.participants = QSpinBox()
        self.participants.setRange(2, 20)
        self.participants.setValue(reglages.transcription_participants)
        self.apercu = Choix(OUI_NON, reglages.apercu)
        self.theme = Choix((("moderne", "Moderne"), ("webcore", "Webcore")), reglages.theme)

        self.chemin = QLineEdit(readOnly=True)
        self.chemin.setMinimumWidth(300)
        self.montrer_dossier(reglages.dossier_enregistrements())
        self.changer = poser(QPushButton(), "Changer...")
        self.changer.setObjectName("langue")  # même petit format que FR et EN
        self.changer.setAutoDefault(False)
        self.changer.clicked.connect(self.choisir_dossier)
        dossier = QHBoxLayout()
        dossier.addWidget(self.chemin, 1)
        dossier.addWidget(self.changer)

        # L'ajout se fait dans l'installateur, une fois Autofill fermé.
        self.ajouter_option = False
        self.options = QLabel(", ".join(tr(o) for o in options_installees()) or tr("Aucune"))
        self.options.setWordWrap(True)
        self.ajouter = poser(QPushButton(), "Ajouter une option...")
        self.ajouter.setObjectName("langue")
        self.ajouter.setAutoDefault(False)
        self.ajouter.clicked.connect(self.demander_option)
        options = QHBoxLayout()
        options.addWidget(self.options, 1)
        options.addWidget(self.ajouter)

        grille = QGridLayout()
        grille.setHorizontalSpacing(24)
        grille.setVerticalSpacing(16)
        # Sans la question, la langue et le nombre de personnes se règlent ici.
        self.lignes_toujours = []
        for ligne, (nom, champ) in enumerate(
            (
                ("Thème", self.theme),
                ("Images par seconde", self.images),
                ("Qualité vidéo", self.qualite),
                ("Souris visible dans la vidéo", self.souris),
                ("Dossier d'enregistrement", dossier),
                ("Transcription après l'enregistrement", self.transcription),
                ("Langue", self.langue),
                ("Participants, vous compris", self.participants),
                ("Aperçu après une capture", self.apercu),
                ("Options installées", options),
            )
        ):
            etiquette = poser(QLabel(), nom)
            grille.addWidget(etiquette, ligne, 0)
            if champ in (dossier, options):
                grille.addLayout(champ, ligne, 1)
            elif champ is self.participants:
                grille.addWidget(champ, ligne, 1, Qt.AlignLeft)
            else:
                grille.addWidget(champ, ligne, 1)
            if champ in (self.langue, self.participants):
                self.lignes_toujours += [etiquette, champ]
        toujours = self.transcription.boutons["toujours"]
        toujours.toggled.connect(self.montrer_toujours)
        self.montrer_toujours(toujours.isChecked())

        note = poser(QLabel(), "Les réglages s'appliquent au prochain enregistrement.")
        note.setObjectName("etat")
        valider = poser(QPushButton(), "Valider")
        valider.setObjectName("principal")
        valider.setDefault(True)
        valider.clicked.connect(self.accept)
        annuler = poser(QPushButton(), "Annuler")
        annuler.setAutoDefault(False)
        annuler.clicked.connect(self.reject)
        boutons = QHBoxLayout()
        boutons.addStretch()
        boutons.addWidget(annuler)
        boutons.addWidget(valider)

        page = QVBoxLayout(self)
        page.setSizeConstraint(QLayout.SetFixedSize)  # s'adapte aux lignes affichées
        page.setContentsMargins(24, 24, 24, 24)
        page.setSpacing(20)
        page.addLayout(grille)
        page.addWidget(note)
        page.addLayout(boutons)

    def demander_option(self):
        self.ajouter_option = True
        self.accept()  # les réglages changés sont gardés

    def montrer_toujours(self, visible):
        for element in self.lignes_toujours:
            element.setVisible(visible)

    def montrer_dossier(self, chemin):
        self.chemin.setText(str(chemin))
        self.chemin.setCursorPosition(0)
        self.chemin.setToolTip(str(chemin))

    def choisir_dossier(self):
        choisi = QFileDialog.getExistingDirectory(
            self, tr("Choisir le dossier d'enregistrement"), self.chemin.text()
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
            souris=self.souris.valeur(),
            dossier=self.dossier,
            transcription=self.transcription.valeur(),
            transcription_langue=self.langue.valeur(),
            transcription_participants=self.participants.value(),
            apercu=self.apercu.valeur(),
            theme=self.theme.valeur(),
        )
