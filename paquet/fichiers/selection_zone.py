"""Choix d'une zone à la souris, sur une photo assombrie des écrans.

Toutes les positions sont en pixels réels du bureau Windows. Chaque écran a sa propre
fenêtre, ce qui donne un résultat exact même si leurs mises à l'échelle diffèrent.
"""

import ctypes

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

import theme_cyber

TAILLE_MIN = 4  # un simple clic ne doit pas créer une image minuscule
ECHAP = 0x1B


class _Voile(QWidget):
    """Fenêtre qui couvre un écran et affiche sa photo assombrie."""

    def __init__(self, selection, zone, photo, ecran_qt):
        super().__init__(
            None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.selection = selection
        self.zone = zone  # place de l'écran sur le bureau, en pixels réels
        self.photo = photo
        self.setScreen(ecran_qt)
        self.setGeometry(ecran_qt.geometry())
        self.setCursor(Qt.CrossCursor)

    def _pixel(self, evenement):
        p = evenement.position() * self.devicePixelRatioF()
        return self.zone.topLeft() + QPoint(int(p.x() // 1), int(p.y() // 1))

    def mousePressEvent(self, evenement):
        if evenement.button() == Qt.LeftButton:
            self.selection.commencer(self._pixel(evenement))
        elif evenement.button() == Qt.RightButton:
            self.selection.annuler()

    def mouseMoveEvent(self, evenement):
        # Windows envoie la suite du mouvement ici, même sur l'autre écran.
        if evenement.buttons() & Qt.LeftButton:
            self.selection.etendre(self._pixel(evenement))

    def mouseReleaseEvent(self, evenement):
        if evenement.button() == Qt.LeftButton:
            self.selection.etendre(self._pixel(evenement))
            self.selection.valider()

    def keyPressEvent(self, evenement):
        if evenement.key() == Qt.Key_Escape:
            self.selection.annuler()

    def closeEvent(self, evenement):
        evenement.accept()
        self.selection.annuler()  # fermeture par Alt+F4

    def paintEvent(self, _evenement):
        p = QPainter(self)
        # On dessine directement en pixels réels de l'écran.
        p.scale(1 / self.devicePixelRatioF(), 1 / self.devicePixelRatioF())
        p.drawImage(0, 0, self.photo)
        cadre = self.selection.rectangle().translated(-self.zone.topLeft())
        entier = QRect(QPoint(0, 0), self.zone.size())
        p.fillRect(entier, QColor(0, 0, 0, 110))
        visible = cadre.intersected(entier)
        if visible.isEmpty():
            return
        p.drawImage(visible.topLeft(), self.photo, visible)
        p.setPen(QColor(theme_cyber.couleur("accent")))
        p.drawRect(cadre.adjusted(-1, -1, 0, 0))  # trait juste à l'extérieur
        if cadre.bottomRight() == visible.bottomRight():
            self._ecrire_taille(p, cadre, entier)

    def _ecrire_taille(self, p, cadre, entier):
        police = QFont("Segoe UI")
        police.setPixelSize(round(14 * self.devicePixelRatioF()))
        p.setFont(police)
        texte = f"{cadre.width()} x {cadre.height()}"
        fond = p.fontMetrics().boundingRect(texte).adjusted(-8, -4, 8, 4)
        fond.moveTopRight(cadre.bottomRight() + QPoint(1, 8))
        if fond.bottom() > entier.bottom():  # pas la place en dessous
            fond.moveBottomRight(cadre.bottomRight() - QPoint(8, 8))
        fond.moveLeft(max(fond.left(), 0))
        p.fillRect(fond, QColor(*theme_cyber.couleur("etiquette")))
        p.setPen(QColor("white"))
        p.drawText(fond, Qt.AlignCenter, texte)


class SelectionZone(QObject):
    """Émet `terminee` avec le rectangle choisi, ou None si l'on annule."""

    terminee = Signal(object)

    def __init__(self, ecrans, photo, origine, parent=None):
        """`photo` : image de tout le bureau, dont le coin est au pixel `origine`."""
        super().__init__(parent)
        self.depart = self.arrivee = None
        self.finie = False
        self.voiles = []
        ecrans_qt = QGuiApplication.screens()
        for ecran in ecrans:
            zone = QRect(ecran.x, ecran.y, ecran.largeur, ecran.hauteur)
            # Qt garde la position réelle du coin de chaque écran.
            ecran_qt = next(
                (e for e in ecrans_qt if e.geometry().topLeft() == zone.topLeft()), None
            )
            if ecran_qt is not None:
                morceau = photo.copy(zone.translated(-origine))
                self.voiles.append(_Voile(self, zone, morceau, ecran_qt))
        self.bureau = QRect()
        for voile in self.voiles:
            self.bureau = self.bureau.united(voile.zone)
        # Échap doit marcher même si Windows n'a pas donné le clavier à l'application.
        self.clavier = QTimer(self, interval=30)
        self.clavier.timeout.connect(self._verifier_echap)

    def ouvrir(self):
        if not self.voiles:
            self.annuler()
            return
        for voile in self.voiles:
            voile.show()
        self.voiles[0].raise_()
        self.voiles[0].activateWindow()
        self.voiles[0].setFocus()
        self.clavier.start()

    def _verifier_echap(self):
        if ctypes.windll.user32.GetAsyncKeyState(ECHAP) & 0x8000:
            self.annuler()

    def rectangle(self):
        if self.depart is None:
            return QRect()
        a, b = self.depart, self.arrivee
        coin = QPoint(min(a.x(), b.x()), min(a.y(), b.y()))
        fin = QPoint(max(a.x(), b.x()), max(a.y(), b.y()))
        return QRect(coin, fin).intersected(self.bureau)  # les deux bords compris

    def commencer(self, point):
        self.depart = self.arrivee = point
        self._redessiner()

    def etendre(self, point):
        if self.depart is not None:
            self.arrivee = point
            self._redessiner()

    def _redessiner(self):
        for voile in self.voiles:
            voile.update()

    def valider(self):
        choix = self.rectangle()
        if choix.width() < TAILLE_MIN or choix.height() < TAILLE_MIN:
            self.depart = self.arrivee = None  # simple clic : on peut recommencer
            self._redessiner()
        else:
            self._finir(choix)

    def annuler(self):
        self._finir(None)

    def _finir(self, choix):
        if self.finie:
            return
        self.finie = True
        self.clavier.stop()
        for voile in self.voiles:
            voile.hide()
            voile.photo = None  # sans attendre, une photo pèse lourd
            voile.deleteLater()
        self.terminee.emit(choix)
