"""Fenêtre d'aperçu : retoucher une capture avant de l'enregistrer."""

import math
import re
from typing import NamedTuple

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QShortcut,
    qGray,
)
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import composants
import theme_cyber
from langue import poser

TAILLE_MIN = 4  # en pixels : un simple clic ne rogne pas et ne trace pas de rectangle
EPAISSEUR = 4  # épaisseur des traits, en pixels de l'image
TAILLE_TEXTE = 26  # hauteur du texte, en pixels de l'image
COULEURS = {
    "Rouge": "#e5383f",
    "Jaune": "#ffc93c",
    "Vert": "#2fa866",
    "Bleu": "#3d7bfd",
    "Noir": "#000000",
    "Blanc": "#ffffff",
}
# « Autre couleur » : 12 teintes sur 4 niveaux de clarté.
NUANCES = [
    QColor.fromHslF(teinte / 360, 0.8, clarte / 100).name()
    for clarte in (30, 45, 60, 75)
    for teinte in range(0, 360, 30)
]


class Retouche(NamedTuple):
    outil: str  # "dessin", "fleche", "rectangle" ou "texte"
    points: tuple  # positions dans l'image
    couleur: QColor
    texte: str = ""


class Etat(NamedTuple):
    """Une étape de l'historique : une image et les retouches posées dessus."""

    fond: QImage
    retouches: tuple = ()


def police_texte(echelle=1.0):
    police = QFont("Segoe UI")
    police.setPixelSize(max(round(TAILLE_TEXTE * echelle), 1))
    police.setWeight(QFont.DemiBold)
    return police


def dessiner(p, retouche):
    """Dessine une retouche. Le pinceau `p` est réglé en pixels de l'image."""
    p.setRenderHint(QPainter.Antialiasing)
    debut, fin = retouche.points[0], retouche.points[-1]
    trait = QPen(retouche.couleur, EPAISSEUR, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(trait)
    p.setBrush(Qt.NoBrush)
    if retouche.outil == "dessin":
        if len(retouche.points) == 1:
            p.drawPoint(debut)
        else:
            chemin = QPainterPath(debut)
            for point in retouche.points[1:]:
                chemin.lineTo(point)
            p.drawPath(chemin)
    elif retouche.outil == "rectangle":
        trait.setJoinStyle(Qt.MiterJoin)
        p.setPen(trait)
        p.drawRect(QRectF(debut, fin).normalized())
    elif retouche.outil == "fleche":
        _dessiner_fleche(p, debut, fin, retouche.couleur)
    elif retouche.outil == "texte":
        police = police_texte()
        p.setFont(police)
        # Le point cliqué est le coin en haut à gauche du texte.
        p.drawText(debut + QPointF(0, QFontMetricsF(police).ascent()), retouche.texte)


def _dessiner_fleche(p, debut, fin, couleur):
    longueur = math.hypot(fin.x() - debut.x(), fin.y() - debut.y())
    if longueur == 0:
        return
    direction = (fin - debut) / longueur
    cote = QPointF(-direction.y(), direction.x())
    pointe = min(EPAISSEUR * 6, longueur)
    base = fin - direction * pointe
    if longueur > pointe:
        p.drawLine(debut, base)
    p.setPen(Qt.NoPen)
    p.setBrush(couleur)
    demi = pointe * 0.5
    p.drawPolygon(QPolygonF([fin, base + cote * demi, base - cote * demi]))


class Toile(QWidget):
    """Affiche l'image, réduite si besoin, et permet de la retoucher à la souris."""

    modifiee = Signal()

    def __init__(self, image):
        super().__init__()
        self.historique = [Etat(image)]  # le dernier état est l'état actuel
        self.image = image  # image actuelle, retouches comprises
        self.outil = None
        self.couleur = QColor(COULEURS["Rouge"])
        self.points = []  # tracé en cours
        self.champ = None  # champ de saisie de l'outil texte
        self.setMinimumSize(320, 180)

    # Passage entre les pixels de l'image et ceux de la fenêtre

    def _echelle(self):
        """Points de la fenêtre par pixel de l'image, sans jamais agrandir."""
        return min(
            self.width() / self.image.width(),
            self.height() / self.image.height(),
            1 / self.devicePixelRatioF(),
        )

    def _place(self):
        """Rectangle occupé par l'image dans la fenêtre."""
        e, dpr = self._echelle(), self.devicePixelRatioF()
        largeur, hauteur = self.image.width() * e, self.image.height() * e
        # Calé sur un pixel entier de l'écran, pour rester net.
        x = round((self.width() - largeur) / 2 * dpr) / dpr
        y = round((self.height() - hauteur) / 2 * dpr) / dpr
        return QRectF(x, y, largeur, hauteur)

    def _point(self, position):
        """Position dans l'image sous la souris, ramenée au bord si l'on déborde."""
        p = (position - self._place().topLeft()) / self._echelle()
        return QPointF(
            min(max(p.x(), 0.0), self.image.width() - 0.01),
            min(max(p.y(), 0.0), self.image.height() - 0.01),
        )

    def cadre(self):
        """Pixels entourés par le tracé en cours, pour le rognage."""
        if not self.points:
            return QRect()
        a, b = (QPoint(int(q.x()), int(q.y())) for q in (self.points[0], self.points[-1]))
        return QRect(
            QPoint(min(a.x(), b.x()), min(a.y(), b.y())),
            QPoint(max(a.x(), b.x()), max(a.y(), b.y())),
        )

    # Actions

    def choisir_outil(self, outil):
        self.valider_texte()
        self.outil = outil
        self.points = []
        formes = {None: Qt.ArrowCursor, "texte": Qt.IBeamCursor}
        self.setCursor(formes.get(outil, Qt.CrossCursor))
        self.update()

    def choisir_couleur(self, couleur, reprendre=True):
        self.couleur = QColor(couleur)
        if self.champ is not None:
            self._styler_champ()
            if reprendre:
                self.champ.setFocus()

    def _ajouter_etat(self, etat):
        self.historique.append(etat)
        self._actualiser_image()

    def _actualiser_image(self):
        etat = self.historique[-1]
        if etat.retouches:
            self.image = etat.fond.copy()
            for retouche in etat.retouches:
                p = QPainter(self.image)
                dessiner(p, retouche)
                p.end()
        else:
            self.image = etat.fond
        self.update()
        self.modifiee.emit()

    def rogner(self, cadre):
        if cadre != self.image.rect():
            self._ajouter_etat(Etat(self.image.copy(cadre)))

    def ajouter(self, retouche):
        etat = self.historique[-1]
        self._ajouter_etat(Etat(etat.fond, (*etat.retouches, retouche)))

    def defaire(self):
        if self.champ is not None:
            self.abandonner_texte()
        elif self.points:
            self.points = []
            self.update()
        elif len(self.historique) > 1:
            self.historique.pop()
            self._actualiser_image()

    # Texte

    def _ouvrir_champ(self, position):
        self.position_texte = self._point(position)
        self.champ = QLineEdit(self)
        self.champ.setFont(police_texte(self._echelle()))
        poser(self.champ, "Écris ici, puis Entrée", "setPlaceholderText")
        self.champ.returnPressed.connect(self.valider_texte)
        self._styler_champ()
        self._placer_champ()
        self.champ.show()
        self.champ.setFocus()

    def _styler_champ(self):
        # Fond clair ou sombre selon la couleur, pour toujours pouvoir se relire.
        fond = theme_cyber.couleur("toile") if qGray(self.couleur.rgb()) > 160 else "#ffffff"
        self.champ.setStyleSheet(
            f"color: {self.couleur.name()}; background: {fond};"
            f"font-size: {self.champ.font().pixelSize()}px; font-weight: 600;"
            f"border: 1px solid {theme_cyber.couleur('accent')}; padding: 0;"
        )

    def _placer_champ(self):
        e = self._echelle()
        coin = self._place().topLeft() + self.position_texte * e
        largeur = max(260, round(self.champ.fontMetrics().height() * 10))
        hauteur = self.champ.sizeHint().height()
        # Le champ reste entier dans la fenêtre, même près d'un bord.
        x = max(0, min(round(coin.x()) - 3, self.width() - largeur))
        y = max(0, min(round(coin.y()) - 1, self.height() - hauteur))
        self.champ.setGeometry(x, y, largeur, hauteur)

    def abandonner_texte(self):
        champ, self.champ = self.champ, None
        if champ is not None:
            champ.hide()
            champ.deleteLater()
            self.setFocus()

    def valider_texte(self):
        if self.champ is None:
            return
        texte = self.champ.text().strip()
        self.abandonner_texte()
        if texte:
            self.ajouter(Retouche("texte", (self.position_texte,), self.couleur, texte))

    def resizeEvent(self, _evenement):
        if self.champ is not None:
            self.champ.setFont(police_texte(self._echelle()))
            self._styler_champ()
            self._placer_champ()

    # Souris

    def mousePressEvent(self, evenement):
        if evenement.button() != Qt.LeftButton or self.outil is None:
            return
        if self.outil == "texte":
            if self.champ is not None:
                self.valider_texte()  # cliquer à côté valide le texte
            elif self._place().contains(evenement.position()):
                self._ouvrir_champ(evenement.position())
            return
        self.points = [self._point(evenement.position())]
        self.update()

    def mouseMoveEvent(self, evenement):
        if not self.points:
            return
        point = self._point(evenement.position())
        if self.outil == "dessin":
            if point != self.points[-1]:
                self.points.append(point)
        else:
            self.points = [self.points[0], point]
        self.update()

    def mouseReleaseEvent(self, evenement):
        if not self.points or evenement.button() != Qt.LeftButton:
            return
        self.mouseMoveEvent(evenement)
        points, cadre = self.points, self.cadre()
        self.points = []
        self.update()
        if self.outil == "rogner":
            if cadre.width() >= TAILLE_MIN and cadre.height() >= TAILLE_MIN:
                self.rogner(cadre)
        elif self.outil == "dessin" or max(cadre.width(), cadre.height()) >= TAILLE_MIN:
            self.ajouter(Retouche(self.outil, tuple(points), self.couleur))

    def paintEvent(self, _evenement):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme_cyber.couleur("toile")))
        place, e = self._place(), self._echelle()
        # Le lissage ne sert que si l'image est réduite.
        reduite = e * self.devicePixelRatioF() < 0.999
        p.setRenderHint(QPainter.SmoothPixmapTransform, reduite)
        p.drawImage(place, self.image)
        if not self.points:
            return
        if self.outil == "rogner":
            self._peindre_rognage(p, place, e)
        else:
            p.setClipRect(place)
            p.translate(place.topLeft())
            p.scale(e, e)
            dessiner(p, Retouche(self.outil, tuple(self.points), self.couleur))

    def _peindre_rognage(self, p, place, e):
        cadre = self.cadre()
        zone = QRectF(
            place.topLeft() + QPointF(cadre.topLeft()) * e, cadre.size().toSizeF() * e
        )
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 140))
        for bande in (
            QRectF(place.topLeft(), QPointF(place.right(), zone.top())),
            QRectF(QPointF(place.left(), zone.bottom()), place.bottomRight()),
            QRectF(QPointF(place.left(), zone.top()), zone.bottomLeft()),
            QRectF(zone.topRight(), QPointF(place.right(), zone.bottom())),
        ):
            p.drawRect(bande)
        p.setPen(QColor(theme_cyber.couleur("accent")))
        p.setBrush(Qt.NoBrush)
        p.drawRect(zone)


class Apercu(QWidget):
    """Émet `fermee` avec True si l'image a été enregistrée, False sinon."""

    fermee = Signal(bool)

    def __init__(self, image, enregistrer):
        """`enregistrer` reçoit l'image finale et lève OSError en cas d'échec."""
        super().__init__()
        poser(self, "Autofill : aperçu", "setWindowTitle")
        self.enregistrer_image = enregistrer
        self.enregistree = False
        self.toile = Toile(image)
        self.toile.modifiee.connect(self.actualiser)

        def icone(nom):
            return composants.icone(
                nom,
                theme_cyber.couleur("texte"),
                theme_cyber.couleur("sur_fort"),
                theme_cyber.couleur("inactif"),
            )

        # Des boutons collés, sans groupe : un second clic repose l'outil.
        self.boutons_outils = {}
        colle = QFrame()
        colle.setObjectName("colle")
        collage = QHBoxLayout(colle)
        collage.setContentsMargins(0, 0, 0, 0)
        collage.setSpacing(0)
        for outil, nom in (
            ("rogner", "Rogner"),
            ("dessin", "Dessin"),
            ("fleche", "Flèche"),
            ("rectangle", "Rectangle"),
            ("texte", "Texte"),
        ):
            bouton = poser(QPushButton(checkable=True), nom)
            bouton.setObjectName("segment")
            bouton.setIcon(icone(outil))
            bouton.setIconSize(QSize(18, 18))
            bouton.setMinimumHeight(34)
            bouton.clicked.connect(
                lambda actif, o=outil: self.choisir_outil(o if actif else None)
            )
            self.boutons_outils[outil] = bouton
            collage.addWidget(bouton)
        outils = QHBoxLayout()
        outils.addWidget(colle)
        outils.addStretch()
        self.bouton_defaire = poser(QPushButton(), "Défaire (Ctrl+Z)")
        self.bouton_defaire.setIcon(icone("defaire"))
        self.bouton_defaire.setObjectName("petit")
        self.bouton_defaire.setMinimumHeight(40)
        self.bouton_defaire.clicked.connect(self.toile.defaire)
        outils.addWidget(self.bouton_defaire)

        self.taille = QLabel()
        self.taille.setObjectName("etat")
        couleurs = QHBoxLayout()
        couleurs.setSpacing(12)
        couleurs.addWidget(poser(QLabel(), "Couleur"))
        self.pastilles = {}
        for nom, couleur in COULEURS.items():
            pastille = poser(QPushButton(checkable=True), nom, "setToolTip")
            poser(pastille, nom, "setAccessibleName")
            pastille.clicked.connect(lambda _=False, c=couleur: self.choisir_couleur(c))
            self.pastilles[couleur] = pastille
            couleurs.addWidget(pastille)
        self.autre = poser(QPushButton(checkable=True), "Autre couleur")
        self.autre.setMinimumHeight(34)
        self.autre.clicked.connect(self.basculer_palette)
        couleurs.addWidget(self.autre)
        couleurs.addStretch()
        couleurs.addWidget(self.taille)
        self.palette_couleurs = self._creer_palette()

        self.erreur = QLabel()
        self.erreur.setObjectName("alerte")
        self.erreur.setWordWrap(True)
        self.erreur.hide()
        annuler = poser(QPushButton(), "Annuler")
        annuler.setMinimumWidth(116)
        annuler.clicked.connect(self.close)
        self.bouton_enregistrer = poser(QPushButton(), "Enregistrer sur le Bureau")
        self.bouton_enregistrer.setObjectName("principal")
        self.bouton_enregistrer.setIcon(
            composants.icone("enregistrer", theme_cyber.couleur("sur_fort"))
        )
        self.bouton_enregistrer.setIconSize(QSize(18, 18))
        self.bouton_enregistrer.clicked.connect(self.enregistrer)
        boutons = QHBoxLayout()
        boutons.setSpacing(12)
        boutons.addStretch()
        boutons.addWidget(annuler)
        boutons.addWidget(self.bouton_enregistrer)

        page = QVBoxLayout(self)
        page.setContentsMargins(16, 16, 16, 16)
        page.setSpacing(12)
        page.addLayout(outils)
        page.addLayout(couleurs)
        page.addWidget(self.palette_couleurs)
        page.addWidget(self.toile, 1)
        page.addWidget(self.erreur)
        page.addLayout(boutons)

        QShortcut(QKeySequence.Undo, self, self.defaire_clavier)
        QShortcut(QKeySequence.Save, self, self.enregistrer)
        QShortcut(Qt.Key_Escape, self, self.echap)
        self.choisir_couleur(COULEURS["Rouge"])
        self.actualiser()

    def _creer_palette(self):
        """Les couleurs s'affichent sur place : pas de fenêtre par-dessus l'aperçu."""
        panneau = QFrame()
        panneau.setObjectName("palette")
        grille = QGridLayout()
        grille.setSpacing(3)
        self.nuances = {}
        for n, couleur in enumerate(NUANCES):
            nuance = QPushButton()
            nuance.setFixedSize(26, 22)
            nuance.setStyleSheet(
                f"QPushButton {{ background: {couleur}; border: none; border-radius: 0; padding: 0; }}"
                "QPushButton:focus { border: 2px solid "
                f"{theme_cyber.couleur('accent')}; }}"
            )
            nuance.setToolTip(couleur)
            nuance.setAccessibleName(couleur)
            nuance.clicked.connect(lambda _=False, c=couleur: self.choisir_couleur(c))
            self.nuances[couleur] = nuance
            grille.addWidget(nuance, n // 12, n % 12)
        self.code = QLineEdit()
        self.code.setMaxLength(7)
        self.code.setFixedSize(110, 34)
        poser(self.code, "Code couleur", "setAccessibleName")
        self.code.textEdited.connect(self.saisir_code)
        self.code.editingFinished.connect(self.verifier_code)
        self.code.returnPressed.connect(self.valider_code)
        self.code_faux = poser(QLabel(), "Code incorrect. Exemple : #e5383f")
        self.code_faux.setObjectName("etat")
        self.code_faux.setAlignment(Qt.AlignRight)
        place = self.code_faux.sizePolicy()
        place.setRetainSizeWhenHidden(True)  # la grille ne bouge pas
        self.code_faux.setSizePolicy(place)
        self.code_faux.hide()
        ligne = QHBoxLayout()
        ligne.addStretch()
        ligne.addWidget(poser(QLabel(), "Code couleur"))
        ligne.addWidget(self.code)
        saisie = QVBoxLayout()
        saisie.addStretch()
        saisie.addLayout(ligne)
        saisie.addWidget(self.code_faux)
        saisie.addStretch()
        dans = QHBoxLayout(panneau)
        dans.setContentsMargins(10, 10, 10, 10)
        dans.addLayout(grille)
        dans.addLayout(saisie, 1)
        panneau.hide()
        return panneau

    def choisir_outil(self, outil):
        for nom, bouton in self.boutons_outils.items():
            bouton.setChecked(nom == outil)
        self.toile.choisir_outil(outil)

    def choisir_couleur(self, couleur, reprendre=True):
        self.toile.choisir_couleur(couleur, reprendre)
        for valeur, pastille in self.pastilles.items():
            choisie = valeur == couleur
            pastille.setChecked(choisie)
            pastille.setStyleSheet(self._style_pastille(valeur, choisie))
        self.couleur_choisie = couleur
        self._styler_autre()
        if self.code.text().lower() != couleur:
            self.code.setText(couleur)
        self.marquer_code(False)

    def _styler_autre(self):
        """« Autre couleur » prend la couleur choisie si elle n'a pas de pastille."""
        couleur = self.couleur_choisie
        autre = couleur not in self.pastilles
        self.autre.setChecked(autre)
        texte = "black" if QColor(couleur).lightness() > 140 else "white"
        self.autre.setStyleSheet(
            "QPushButton { padding: 5px 12px; }"
            + (f"QPushButton:checked {{ background: {couleur}; color: {texte}; }}")
        )

    def basculer_palette(self):
        self._styler_autre()  # le clic ne doit pas changer son apparence
        self.palette_couleurs.setVisible(self.palette_couleurs.isHidden())

    # Code couleur : seul un code complet et juste change la couleur

    @staticmethod
    def _code_juste(texte):
        return re.fullmatch("#[0-9a-fA-F]{6}", texte) is not None

    def saisir_code(self, texte):
        if self._code_juste(texte):
            self.choisir_couleur(texte.lower(), reprendre=False)
        else:
            self.marquer_code(len(texte) == self.code.maxLength())

    def verifier_code(self):
        self.marquer_code(not self._code_juste(self.code.text()))

    def valider_code(self):
        self.verifier_code()
        if self._code_juste(self.code.text()) and self.toile.champ is not None:
            self.toile.champ.setFocus()

    def marquer_code(self, faux):
        self.code.setStyleSheet(
            f"border: 2px dashed {theme_cyber.couleur('erreur')};" if faux else ""
        )
        self.code_faux.setVisible(faux)

    @staticmethod
    def _style_pastille(couleur, choisie):
        bord, couleur_bord = (
            (4, theme_cyber.couleur("accent")) if choisie else (1, theme_cyber.couleur("bord"))
        )
        cote = 32 - 2 * bord  # même taille totale, choisie ou non
        return (
            f"background: {couleur}; border: {bord}px solid {couleur_bord};"
            "border-radius: 16px; padding: 0;"
            f"min-width: {cote}px; max-width: {cote}px;"
            f"min-height: {cote}px; max-height: {cote}px;"
        )

    def defaire_clavier(self):
        """Ctrl+Z pendant une saisie ne défait que la frappe."""
        if self.code.hasFocus():
            self.code.undo()
        elif self.toile.champ is not None:
            self.toile.champ.undo()
        else:
            self.toile.defaire()

    def echap(self):
        """Échap quitte la saisie sans rien perdre, sinon pose l'outil."""
        if self.code.hasFocus():
            (self.toile.champ or self.toile).setFocus()
        elif self.toile.champ is not None:
            self.toile.valider_texte()  # Ctrl+Z retire le texte ensuite
        else:
            self.choisir_outil(None)

    def actualiser(self):
        image = self.toile.image
        self.taille.setText(f"{image.width()} x {image.height()} pixels")
        self.bouton_defaire.setEnabled(len(self.toile.historique) > 1)
        if self.toile.outil == "rogner":
            self.choisir_outil(None)  # un rognage à la fois

    def ouvrir(self, ecran_qt):
        """Affiche la fenêtre au milieu de l'écran, à une taille adaptée à l'image."""
        libre = ecran_qt.availableGeometry()
        image = self.toile.image.size() / ecran_qt.devicePixelRatio()
        taille = (image + QSize(32, 220)).expandedTo(QSize(760, 480))
        taille = taille.boundedTo(libre.size() * 0.85)
        self.setScreen(ecran_qt)
        cadre = QRect(QPoint(0, 0), taille)
        cadre.moveCenter(libre.center())
        self.setGeometry(cadre)
        self.show()
        self.raise_()
        self.activateWindow()
        self.bouton_enregistrer.setFocus()

    def enregistrer(self):
        self.toile.valider_texte()  # un texte pas encore validé compte aussi
        try:
            self.enregistrer_image(self.toile.image)
        except OSError as e:
            # L'aperçu reste ouvert : l'image n'est pas perdue.
            poser(self.erreur, f"L'enregistrement a échoué. {e}")
            self.erreur.show()
            return
        self.enregistree = True
        self.close()

    def closeEvent(self, evenement):
        evenement.accept()
        self.fermee.emit(self.enregistree)
