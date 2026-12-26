"""Composants communs aux deux thèmes : interrupteur, choix collé, icône, place réservée."""

import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import theme_cyber
from langue import poser


class GardeDoubleClic(QObject):
    """Ignore le second clic d'un double clic sur un bouton qui vient d'en remplacer un autre.

    Seule la souris est concernée : le clavier et `click()` marchent tout de suite.
    """

    def __init__(self, parent, boutons):
        super().__init__(parent)
        self.debut = None
        for bouton in boutons:
            bouton.installEventFilter(self)

    def armer(self):
        self.debut = time.monotonic()

    def eventFilter(self, objet, evenement):
        if self.debut is None or evenement.type() not in (
            QEvent.MouseButtonPress,
            QEvent.MouseButtonDblClick,
        ):
            return False
        delai = QApplication.doubleClickInterval() / 1000
        return time.monotonic() - self.debut < delai


class Interrupteur(QAbstractButton):
    """Marche ou arrêt. Espace le bascule, comme une case à cocher."""

    def __init__(self, nom, actif=True):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(actif)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(self.sizeHint())
        poser(self, nom, "setAccessibleName")

    def sizeHint(self):
        return QSize(58, 32)  # 3 pixels libres autour pour le cadre du focus

    def hitButton(self, point):
        return self.rect().contains(point)

    def paintEvent(self, evenement):
        p = QPainter(self)
        cadre = QRectF(3, 3, 52, 26)
        actif = self.isChecked()
        if theme_cyber.STYLE_ACTIF == "cyber":
            focus = QColor(theme_cyber.CYAN)
            p.setPen(QPen(QColor("#ffffff"), 2))
            p.setBrush(QColor("#ffffff" if actif else theme_cyber.BLEU_NUIT))
            p.drawRect(cadre.adjusted(1, 1, -1, -1))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme_cyber.BLEU if actif else "#ffffff"))
            p.drawRect(QRectF(31 if actif else 7, 7, 20, 18))
            if self.hasFocus():
                p.setPen(QPen(focus, 2))
                p.setBrush(Qt.NoBrush)
                p.drawRect(QRectF(self.rect()).adjusted(1, 1, -1, -1))
            return
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#3d63dd" if actif else "#434859"))
        p.drawRoundedRect(cadre, 13, 13)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(42 if actif else 16, 16), 10, 10)
        if self.hasFocus():
            p.setPen(QPen(QColor("#7c9cff"), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 15, 15)


class ChoixColle(QFrame):
    """Liste courte en boutons collés, dont un seul est choisi."""

    def __init__(self, options, valeur, nom=""):
        super().__init__()
        self.setObjectName("colle")
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        if nom:
            poser(self, nom, "setAccessibleName")
        self.groupe = QButtonGroup(self)
        self.boutons = {}
        ligne = QHBoxLayout(self)
        ligne.setContentsMargins(0, 0, 0, 0)
        ligne.setSpacing(0)
        for code, texte in options:
            bouton = poser(QPushButton(checkable=True), texte)
            bouton.setObjectName("segment")
            bouton.setAutoDefault(False)
            bouton.setChecked(code == valeur)
            self.groupe.addButton(bouton)
            self.boutons[code] = bouton
            ligne.addWidget(bouton)

    def valeur(self):
        return next(code for code, b in self.boutons.items() if b.isChecked())


def ligne(nom, champ):
    """Le nom à gauche, le champ à droite."""
    rangee = QWidget()
    disposition = QHBoxLayout(rangee)
    disposition.setContentsMargins(0, 0, 0, 0)
    disposition.setSpacing(12)
    disposition.addWidget(poser(QLabel(), nom))
    disposition.addStretch()
    disposition.addWidget(champ)
    return rangee


def icone_reglages(couleur):
    """Deux curseurs, dessinés : aucune police ne fournit l'icône."""
    image = QPixmap(40, 40)
    image.setDevicePixelRatio(2)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setPen(QPen(QColor(couleur), 2, Qt.SolidLine, Qt.FlatCap))
    for y, x in ((6, 5), (14, 10)):  # hauteur de la ligne, bord gauche du curseur
        p.drawLine(1, y, x, y)
        p.drawLine(x + 5, y, 19, y)
        p.drawRect(x, y - 3, 5, 6)
    p.end()
    return QIcon(image)


# Traits des icônes, sur une grille de 24 sur 24. Un point répété ferme le contour.
TRAITS = {
    "fichier": (
        ((5, 3), (14, 3), (19, 8), (19, 21), (5, 21), (5, 3)),
        ((14, 3), (14, 8), (19, 8)),
        ((12, 18), (12, 12)),
        ((9, 15), (12, 12), (15, 15)),
    ),
    "rogner": (((7, 2), (7, 17), (22, 17)), ((2, 7), (17, 7), (17, 22))),
    "dessin": (
        ((4, 20), (5, 15), (16, 4), (20, 8), (9, 19), (4, 20)),
        ((13, 7), (17, 11)),
    ),
    "fleche": (((5, 19), (19, 5)), ((9, 5), (19, 5), (19, 15))),
    "rectangle": (((3, 6), (21, 6), (21, 18), (3, 18), (3, 6)),),
    "texte": (((5, 7), (5, 4), (19, 4), (19, 7)), ((12, 4), (12, 20)), ((9, 20), (15, 20))),
    "defaire": (((9, 5), (4, 10), (9, 15)),),  # et l'arc, ajouté plus bas
    "enregistrer": (((12, 4), (12, 15)), ((7, 10), (12, 15), (17, 10)), ((4, 20), (20, 20))),
}


def _trace(nom, couleur):
    image = QPixmap(64, 64)
    image.fill(Qt.transparent)
    chemin = QPainterPath()
    for points in TRAITS[nom]:
        chemin.moveTo(*points[0])
        for point in points[1:]:
            chemin.lineTo(*point)
    if nom == "defaire":
        chemin.moveTo(4, 10)
        chemin.lineTo(15, 10)
        chemin.arcTo(QRectF(10, 10, 10, 10), 90, -180)
        chemin.lineTo(11, 20)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(64 / 24, 64 / 24)
    p.setPen(QPen(QColor(couleur), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(chemin)
    p.end()
    return image


def icone(nom, couleur, coche=None, grise=None):
    """Icône dessinée, avec sa couleur quand le bouton est choisi ou grisé."""
    dessin = QIcon()
    dessin.addPixmap(_trace(nom, couleur), QIcon.Normal, QIcon.Off)
    if coche:
        dessin.addPixmap(_trace(nom, coche), QIcon.Normal, QIcon.On)
    if grise:
        dessin.addPixmap(_trace(nom, grise), QIcon.Disabled, QIcon.Off)
    return dessin


def place_reservee(hauteur, *widgets):
    """Garde `hauteur` pixels libres pour des messages : rien ne saute quand ils arrivent.

    Un message plus long agrandit la place au lieu d'être coupé.
    """
    colonne = QVBoxLayout()
    colonne.setSpacing(4)
    colonne.setAlignment(Qt.AlignTop)
    for widget in widgets:
        colonne.addWidget(widget)
    # Un widget, pas une simple mise en page : vide, Qt retirerait aussi son espacement.
    place = QWidget()
    ligne = QHBoxLayout(place)
    ligne.setContentsMargins(0, 0, 0, 0)
    ligne.addStrut(hauteur)
    ligne.addLayout(colonne)
    return place


def deux_lignes(etiquette):
    etiquette.ensurePolished()  # la police vient de la feuille de style
    return 2 * etiquette.fontMetrics().lineSpacing()
