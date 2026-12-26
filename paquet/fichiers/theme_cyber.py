"""Style « Cybercore » d'Autofill : bleu uni, polices pixel, cadres blancs.

C'est le « Thème 2 » des réglages. Le « Thème 1 » (« classique ») est dans app.STYLE.
"""

from pathlib import Path

import ctypes
import sys

from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QPainter,
    QPalette,
)
from PySide6.QtWidgets import QHBoxLayout, QWidget

STYLE_ACTIF = "cyber"  # remplacé au lancement d'après le réglage « Thème »

# Couleurs des fenêtres dessinées à la main (aperçu, sélection de zone).
COULEURS = {
    "cyber": {"accent": "#99ffff", "toile": "#000046", "bord": "#7b78e6",
              "etiquette": (20, 16, 200, 230), "texte": "#ffffff", "sur_fort": "#1410c8",
              "inactif": "#7b78e6", "erreur": "#ff2bd6"},
    "classique": {"accent": "#7c9cff", "toile": "#14151b", "bord": "#4a4f61",
                  "etiquette": (30, 32, 41, 230), "texte": "#e6e8ef",
                  "sur_fort": "#ffffff", "inactif": "#6d7283", "erreur": "#ffd48a"},
}


def couleur(nom):
    return COULEURS.get(STYLE_ACTIF, COULEURS["classique"])[nom]

POLICES = Path(__file__).parent / "polices"

BLEU = "#1410c8"
BLEU_NUIT = "#000046"
CYAN = "#99ffff"
ROSE = "#ff2bd6"
GRIS_BLEU = "#7b78e6"

STYLE = f"""
QWidget {{ font-family: 'VT323'; font-size: 21px; color: #ffffff; }}
QMainWindow, QMessageBox, QDialog, QWidget#centre {{ background: {BLEU}; }}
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
QFrame#depot {{ background: {BLEU_NUIT}; border: 2px dashed {CYAN}; }}
QFrame#palette {{ background: {BLEU_NUIT}; }}
QWidget#centre QLabel#alerte {{ padding: 0 6px; }}

QPushButton {{
    background: {BLEU_NUIT}; color: #ffffff; border: 2px solid #ffffff;
    border-radius: 0; padding: 9px 14px;
}}
QPushButton:hover {{ background: #2a2a80; }}
QPushButton:focus {{ border-color: {CYAN}; }}
QPushButton:disabled {{ color: {GRIS_BLEU}; border: 2px solid {GRIS_BLEU}; background: transparent; }}
QPushButton#principal, QPushButton:checked {{ background: #ffffff; color: {BLEU}; }}
QPushButton#principal:hover, QPushButton:checked:hover {{ background: #d8f6ff; }}
QPushButton#principal:disabled {{ background: transparent; color: {GRIS_BLEU}; }}
QPushButton#arreter:enabled {{ background: #b3008f; color: #ffffff; border-color: #ffffff; }}
QPushButton#arreter:enabled:hover {{ background: #cc14a6; }}
QPushButton#arreter:enabled:focus {{ border-color: {CYAN}; }}
QPushButton#petit {{ padding: 3px 10px; }}
QPushButton#entete {{ padding: 0; font-size: 19px; }}
QFrame#colle {{ background: {BLEU_NUIT}; border: 2px solid #ffffff; }}
QPushButton#segment {{ background: transparent; border: 2px solid transparent; padding: 1px 8px; }}
QPushButton#segment:hover {{ background: #2a2a80; }}
QPushButton#segment:checked {{ background: #ffffff; color: {BLEU}; }}
QPushButton#segment:focus {{ border-color: {CYAN}; }}
QPushButton#segment:checked:focus {{ border-color: {ROSE}; }}

QProgressBar {{
    background: {BLEU_NUIT}; border: 1px solid #ffffff; border-radius: 0;
    text-align: center; color: #ffffff;
}}
QProgressBar::chunk {{ background: #ffffff; }}
QProgressBar#niveau {{ max-height: 14px; min-height: 14px; }}
QProgressBar#niveau::chunk {{ background: #ffffff; width: 7px; margin: 2px 1px; }}
QProgressBar#avancement {{ max-height: 14px; min-height: 14px; }}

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
QScrollArea#defilement {{ background: transparent; border: none; }}
QScrollArea#defilement QScrollBar:vertical {{
    background: transparent; border: none; width: 8px; margin: 0;
}}
QScrollArea#defilement QScrollBar::handle:vertical {{ background: {GRIS_BLEU}; min-height: 30px; }}
QScrollArea#defilement QScrollBar::add-page, QScrollArea#defilement QScrollBar::sub-page {{
    background: transparent;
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
    """Logo à gauche, `boutons` (FR, EN, réglages) à droite."""
    ligne = QHBoxLayout()
    ligne.setSpacing(4)
    ligne.addWidget(TitreGlitch())
    ligne.addStretch()
    for bouton in boutons:
        ligne.addWidget(bouton, 0, Qt.AlignVCenter)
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
