"""Style « Cybercore » d'Autofill : bleu électrique, polices pixel, cadres blancs.

Pour revenir à l'ancien style sombre, mettre STYLE_ACTIF = "classique".
"""

from pathlib import Path

import ctypes
import random
import sys

from PySide6.QtCore import QDir, QEvent, QObject, QPoint, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QPainter,
    QPalette,
    QPixmap,
)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

STYLE_ACTIF = "cyber"  # choisi au lancement d'après le réglage « Thème »

# Couleurs des fenêtres dessinées à la main (aperçu, sélection de zone).
COULEURS = {
    "cyber": {"accent": "#99ffff", "toile": "#000046", "bord": "#7b78e6",
              "etiquette": (20, 16, 200, 230)},
    "classique": {"accent": "#7c9cff", "toile": "#14151b", "bord": "#4a4f61",
                  "etiquette": (30, 32, 41, 230)},
}


def couleur(nom):
    return COULEURS.get(STYLE_ACTIF, COULEURS["classique"])[nom]

POLICES = Path(__file__).parent / "polices"
IMAGES = Path(__file__).parent / "images"

BLEU = "#1410c8"
BLEU_CLAIR = "#2a1cff"
BLEU_NUIT = "#000046"
CYAN = "#99ffff"
ROSE = "#ff2bd6"
GRIS_BLEU = "#7b78e6"

STYLE = f"""
QWidget {{ font-family: 'VT323'; font-size: 21px; color: #ffffff; }}
QMainWindow, QMessageBox {{ background: {BLEU}; }}
QDialog, QWidget#centre {{
    background: qlineargradient(x1:0, y1:0, x2:0.35, y2:1,
        stop:0 {BLEU_CLAIR}, stop:0.55 {BLEU}, stop:1 #0a0880);
}}
QLabel {{ background: transparent; }}
QLabel#duree {{
    font-size: 84px; color: #ffffff; background: {BLEU_NUIT};
    border: 2px solid #ffffff; padding: 0 0 4px 0;
}}
QLabel#titre {{ font-family: 'Silkscreen'; font-size: 15px; color: {CYAN}; }}
QLabel#etat {{ color: {CYAN}; }}
QLabel#alerte {{
    background: {BLEU_NUIT}; color: #ffb8f0; border: 2px dashed {ROSE}; padding: 8px;
}}
QLabel#depot {{ background: {BLEU_NUIT}; border: 2px dashed {CYAN}; padding: 8px; }}
QFrame#separateur {{
    background: transparent; border: none; border-top: 1px dashed {CYAN};
    max-height: 1px; min-height: 1px;
}}

QPushButton {{
    background: rgba(0, 0, 70, 110); color: #ffffff; border: 2px solid #ffffff;
    border-radius: 0; padding: 7px 14px;
}}
QPushButton:hover {{ background: rgba(255, 255, 255, 40); }}
QPushButton:focus {{ border-color: {CYAN}; }}
QPushButton:disabled {{ color: {GRIS_BLEU}; border: 2px dashed {GRIS_BLEU}; background: transparent; }}
QPushButton#principal, QPushButton:checked {{ background: #ffffff; color: {BLEU}; }}
QPushButton#principal:hover, QPushButton:checked:hover {{ background: #d8f6ff; }}
QPushButton#principal:disabled {{ background: transparent; color: {GRIS_BLEU}; }}
QPushButton#arreter:enabled {{ background: {ROSE}; color: #ffffff; border-color: #ffffff; }}
QPushButton#arreter:enabled:hover {{ background: #ff5ee0; }}
QPushButton#source {{ padding: 1px 0; font-size: 19px; min-width: 54px; }}
QPushButton#source:checked {{ background: #ffffff; color: {BLEU}; }}
QPushButton#langue {{ padding: 2px 8px; font-size: 19px; }}

QProgressBar {{
    background: {BLEU_NUIT}; border: 1px solid #ffffff; border-radius: 0;
    text-align: center; color: #ffffff;
}}
QProgressBar::chunk {{ background: #ffffff; }}
QProgressBar#niveau {{ max-height: 14px; min-height: 14px; }}
QProgressBar#niveau::chunk {{ background: #ffffff; width: 7px; margin: 2px 1px; }}

QMenu {{ background: {BLEU}; border: 2px solid #ffffff; padding: 2px; }}
QMenu::item {{ padding: 8px 18px; color: #ffffff; }}
QMenu::item:selected {{ background: #ffffff; color: {BLEU}; }}
QToolTip {{
    background: #ffffff; color: {BLEU}; border: 1px solid {BLEU};
    font-family: 'VT323'; font-size: 19px; padding: 2px 4px;
}}

QLineEdit, QSpinBox, QComboBox {{
    background: {BLEU_NUIT}; color: #ffffff; border: 1px solid #ffffff;
    border-radius: 0; padding: 2px 6px; min-height: 28px;
    selection-background-color: #ffffff; selection-color: {BLEU};
}}
QSpinBox {{ min-width: 70px; }}
QComboBox QAbstractItemView {{
    background: {BLEU}; color: #ffffff; border: 1px solid #ffffff;
    selection-background-color: #ffffff; selection-color: {BLEU};
}}
QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; }}
QRadioButton {{ margin-right: 22px; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 18px; height: 18px; border: none; background: transparent;
    image: url(cyber:case_vide.png);
}}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    image: url(cyber:case_croix.png);
}}
QScrollBar:vertical, QScrollBar:horizontal {{ background: {BLEU_NUIT}; border: 1px solid #ffffff; }}
QScrollBar::handle {{ background: #ffffff; min-height: 20px; min-width: 20px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
"""


def charger_polices():
    """Ajoute VT323 et Silkscreen (dossier « polices ») sans les installer dans Windows."""
    for fichier in sorted(POLICES.glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(fichier)) < 0:
            print(f"Police non chargée : {fichier.name}")


def appliquer(application):
    QDir.addSearchPath("cyber", str(IMAGES))
    application.setStyle("Fusion")
    application.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    charger_polices()
    palette = application.palette()
    for role, couleur in (
        (QPalette.Window, BLEU),
        (QPalette.Base, BLEU_NUIT),
        (QPalette.AlternateBase, BLEU),
        (QPalette.Button, BLEU),
        (QPalette.WindowText, "#ffffff"),
        (QPalette.Text, "#ffffff"),
        (QPalette.ButtonText, "#ffffff"),
        (QPalette.ToolTipBase, "#ffffff"),
        (QPalette.ToolTipText, BLEU),
        (QPalette.Accent, CYAN),
        (QPalette.Highlight, "#ffffff"),
        (QPalette.HighlightedText, BLEU),
    ):
        for groupe in (QPalette.Active, QPalette.Inactive):
            palette.setColor(groupe, role, QColor(couleur))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(GRIS_BLEU))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(GRIS_BLEU))
    palette.setColor(QPalette.Disabled, QPalette.WindowText, QColor(GRIS_BLEU))
    application.setPalette(palette)
    application.setStyleSheet(STYLE)
    # Barre de titre Windows en bleu, pour toutes les fenêtres de l'app.
    application._barre_bleue = BarreTitreBleue(application)
    application.installEventFilter(application._barre_bleue)


# Décor


SIGNES = "0123456789ABCDEF:/#*=+<>[]{}$%&アイウエオカキクケコサシスセソタチツテト"


class FondCyber(QWidget):
    """Fond de la fenêtre : dégradé bleu, code qui défile en filigrane, lignes d'écran."""

    def __init__(self):
        super().__init__()
        self.setObjectName("centre")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._code = None
        self.lignes = LignesEcran(self)

    def resizeEvent(self, evenement):
        self._code = None  # redessiné à la bonne taille au prochain affichage
        self.lignes.setGeometry(self.rect())
        self.lignes.raise_()
        super().resizeEvent(evenement)

    def childEvent(self, evenement):
        super().childEvent(evenement)
        if evenement.added() and hasattr(self, "lignes"):
            self.lignes.raise_()  # les lignes restent par-dessus tout

    def _dessiner_code(self):
        ratio = self.devicePixelRatioF()
        image = QPixmap(self.size() * ratio)
        image.setDevicePixelRatio(ratio)
        image.fill(Qt.transparent)
        peintre = QPainter(image)
        police = QFont("VT323")
        police.setPixelSize(15)
        peintre.setFont(police)
        peintre.setPen(QColor(70, 70, 255, 95))
        hasard = random.Random(42)  # même motif à chaque lancement
        largeur = max(1, self.width() // 8 + 2)
        for y in range(12, self.height() + 15, 15):
            ligne = "".join(hasard.choice(SIGNES) for _ in range(largeur))
            peintre.drawText(2, y, ligne)
        peintre.end()
        return image

    def paintEvent(self, evenement):
        super().paintEvent(evenement)  # dégradé de la feuille de style
        if self._code is None:
            self._code = self._dessiner_code()
        QPainter(self).drawPixmap(0, 0, self._code)


class LignesEcran(QWidget):
    """Fines lignes horizontales façon vieil écran. Laisse passer les clics."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

    def paintEvent(self, evenement):
        peintre = QPainter(self)
        couleur = QColor(0, 0, 0, 38)
        for y in range(0, self.height(), 3):
            peintre.fillRect(0, y, self.width(), 1, couleur)


class TitreGlitch(QWidget):
    """« AUTOFILL » avec un décalage rose et cyan, comme un écran qui grésille."""

    def __init__(self, texte="AUTOFILL"):
        super().__init__()
        self.texte = texte
        self.police = QFont("Silkscreen")
        self.police.setPixelSize(38)
        self.police.setBold(True)
        self.police.setLetterSpacing(QFont.AbsoluteSpacing, 3)
        self.police.setStyleStrategy(QFont.NoAntialias)
        self.setMinimumHeight(48)
        self.setMinimumWidth(QFontMetrics(self.police).horizontalAdvance(texte) + 10)

    def paintEvent(self, evenement):
        peintre = QPainter(self)
        peintre.setFont(self.police)
        base = self.height() - 8
        for couleur, decalage in ((ROSE, 3), ("#00f0ff", -3), ("#ffffff", 0)):
            peintre.setPen(QColor(couleur))
            peintre.drawText(QPoint(4 + decalage, base), self.texte)


def entete_logo(boutons):
    """Logo et sous-titre à gauche, `boutons` (FR, EN, réglages) à droite."""
    gauche = QVBoxLayout()
    gauche.setSpacing(0)
    gauche.addWidget(TitreGlitch())
    sous_titre = QLabel("> enregistre_transcrit_capture")
    sous_titre.setObjectName("etat")
    gauche.addWidget(sous_titre)
    ligne = QHBoxLayout()
    ligne.setSpacing(4)
    ligne.addLayout(gauche)
    ligne.addStretch()
    for bouton in boutons:
        ligne.addWidget(bouton, 0, Qt.AlignTop)
    return ligne


class BarreTitreBleue(QObject):
    """Colore la barre de titre Windows 11 (sans effet sur Windows 10)."""

    def eventFilter(self, objet, evenement):
        if (
            evenement.type() == QEvent.Show
            and isinstance(objet, QWidget)
            and objet.isWindow()
            and sys.platform == "win32"
        ):
            colorer_barre(objet)
        return False


def colorer_barre(fenetre):
    try:
        hwnd = int(fenetre.winId())
        dwm = ctypes.windll.dwmapi
        for attribut, couleur in ((35, 0x00C81014), (36, 0x00FFFFFF), (34, 0x00FFFFFF)):
            valeur = ctypes.c_uint(couleur)
            dwm.DwmSetWindowAttribute(hwnd, attribut, ctypes.byref(valeur), 4)
    except (AttributeError, OSError):
        pass
