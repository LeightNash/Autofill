"""Zone « Capture » : photographie un écran ou une zone et l'enregistre en PNG sur le Bureau.

Indépendant de l'enregistrement des calls.
"""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRect, QStandardPaths, QTimer
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import composants
import theme_cyber
from ecran import lister_ecrans
from langue import poser
from reglages import lire
from texte_image import LectureTexte

ATTENTE = 250  # millisecondes laissées à Windows pour effacer la fenêtre


class ErreurCaptureEcran(OSError):
    """L'image n'a pas pu être prise ou enregistrée."""


def photographier(x, y, largeur, hauteur):
    """Image d'une partie du bureau, en pixels réels, sans mise à l'échelle."""
    import mss  # chargé ici, comme les fenêtres plus bas : l'application s'ouvre plus vite
    from mss.exception import ScreenShotError

    zone = {"left": x, "top": y, "width": largeur, "height": hauteur}
    try:
        with mss.mss() as appareil:
            photo = appareil.grab(zone)
    except ScreenShotError as e:
        raise ErreurCaptureEcran(f"Windows a refusé la capture. Détail : {e}") from e
    image = QImage(
        bytes(photo.bgra), photo.width, photo.height, photo.width * 4, QImage.Format_RGB32
    )
    return image.copy()  # l'image garde ainsi ses propres données


def enregistrer_sur_bureau(image, date):
    """Enregistre l'image en PNG, au nom de la date de capture. Renvoie son chemin."""
    # Windows donne le vrai chemin, même si le Bureau est déplacé par OneDrive.
    bureau = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
    if not bureau:
        raise ErreurCaptureEcran("Le dossier du Bureau est introuvable.")
    nom = f"Capture_{date:%Y-%m-%d_%Hh%Mm%S}"
    chemin = Path(bureau, f"{nom}.png")
    numero = 2
    while chemin.exists():  # deux captures dans la même seconde
        chemin = Path(bureau, f"{nom}_{numero}.png")
        numero += 1
    if not image.save(str(chemin), "PNG"):
        chemin.unlink(missing_ok=True)
        raise ErreurCaptureEcran(f"Impossible d'écrire l'image dans {bureau}.")
    return chemin


class ZoneCapture(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.boutons_ecran = [poser(QPushButton(), f"Écran {n}") for n in (1, 2)]
        self.bouton_zone = poser(QPushButton(), "Zone")
        poser(
            self.bouton_zone,
            "Trace un rectangle à la souris. Échap pour annuler.",
            "setToolTip",
        )
        self.bouton_zone.clicked.connect(lambda: self.capturer_zone(self._traiter))
        self.bouton_texte = poser(QPushButton(), "Copier le texte d'une zone")
        poser(
            self.bouton_texte, "Entoure du texte à l'écran pour le copier.", "setToolTip"
        )
        self.bouton_texte.clicked.connect(lambda: self.capturer_zone(self._lire_texte))
        self.lecture = LectureTexte(self)
        self.lecture.lu.connect(self._texte_lu)
        self.lecture.echec.connect(self._lecture_ratee)
        self.apercus = []  # aperçus ouverts
        self.message = QLabel()  # vide au repos, sa place est réservée
        self.message.setObjectName("etat")
        self.message.setWordWrap(True)

        ecart = 8 if theme_cyber.STYLE_ACTIF == "cyber" else 12  # écran de 768 px de haut
        ligne = QHBoxLayout()
        ligne.setSpacing(12)
        for numero, bouton in enumerate(self.boutons_ecran, 1):
            bouton.clicked.connect(lambda _=False, n=numero: self.capturer_ecran(n))
            ligne.addWidget(bouton)
        ligne.addWidget(self.bouton_zone)
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(ecart)
        page.addLayout(ligne)
        page.addWidget(self.bouton_texte)
        page.addWidget(
            composants.place_reservee(composants.deux_lignes(self.message), self.message)
        )

        application = QGuiApplication.instance()
        application.screenAdded.connect(self.actualiser)
        application.screenRemoved.connect(self.actualiser)
        self.actualiser()

    def actualiser(self):
        """Grise les boutons des écrans qui ne sont pas branchés."""
        nombre = len(lister_ecrans())
        for numero, bouton in enumerate(self.boutons_ecran, 1):
            bouton.setEnabled(numero <= nombre)

    def capturer_ecran(self, numero):
        self._masquer_puis(lambda: self._photographier_ecran(numero))

    def _photographier_ecran(self, numero):
        ecrans = lister_ecrans()
        if numero > len(ecrans):
            raise ErreurCaptureEcran(f"L'écran {numero} n'est pas branché.")
        ecran = ecrans[numero - 1]
        image = photographier(ecran.x, ecran.y, ecran.largeur, ecran.hauteur)
        self._revenir()
        self._traiter(image)

    def capturer_zone(self, suite):
        """Fait tracer une zone, puis donne son image à `suite`."""
        self._masquer_puis(lambda: self._choisir_zone(suite))

    def _choisir_zone(self, suite):
        from selection_zone import SelectionZone

        ecrans = lister_ecrans()
        bureau = QRect()
        for e in ecrans:
            bureau = bureau.united(QRect(e.x, e.y, e.largeur, e.hauteur))
        # La photo est prise avant le voile sombre : l'image finale reste intacte.
        photo = photographier(bureau.x(), bureau.y(), bureau.width(), bureau.height())

        def terminee(choix):
            self.selection.deleteLater()  # libère la photo des écrans
            self._revenir()
            if choix is not None:
                suite(photo.copy(choix.translated(-bureau.topLeft())))

        self.selection = SelectionZone(ecrans, photo, bureau.topLeft(), self)
        self.selection.terminee.connect(terminee)
        self.selection.ouvrir()

    def _masquer_puis(self, suite):
        """Cache l'application puis appelle `suite`, qui doit la faire revenir."""
        fenetre = self.window()
        fenetre.setWindowOpacity(0)  # invisible tout de suite, sans animation
        fenetre.hide()
        for apercu in self.apercus:
            apercu.setWindowOpacity(0)
            apercu.hide()

        def executer():
            try:
                suite()
            except Exception as e:
                # Quoi qu'il arrive, la fenêtre doit réapparaître.
                self._revenir()
                poser(self.message, f"La capture a échoué. {e}")
                if not isinstance(e, OSError):
                    raise

        QTimer.singleShot(ATTENTE, executer)

    def _revenir(self):
        self.date = datetime.now()
        for fenetre in (*self.apercus, self.window()):
            fenetre.setWindowOpacity(1)
            fenetre.show()
        self.window().activateWindow()

    def _traiter(self, image):
        """Ouvre l'aperçu, ou enregistre directement si l'aperçu est désactivé."""
        if lire().apercu:
            self._ouvrir_apercu(image)
            return
        try:
            chemin = enregistrer_sur_bureau(image, self.date)
        except OSError as e:
            # L'aperçu évite de perdre l'image et permet de réessayer.
            self._ouvrir_apercu(image)
            poser(self.message, f"La capture a échoué. {e}")
        else:
            poser(self.message, f"Enregistrée sur le Bureau : {chemin.name}")

    # SnipText : l'image lue n'est jamais enregistrée

    def _lire_texte(self, image):
        self.bouton_texte.setEnabled(False)
        poser(self.message, "Lecture du texte")
        self.lecture.demarrer(image)

    def _texte_lu(self, texte):
        self.bouton_texte.setEnabled(True)
        if not texte:
            poser(self.message, "Aucun texte trouvé. Le presse-papiers n'a pas changé.")
            return
        presse_papiers = QGuiApplication.clipboard()
        presse_papiers.setText(texte)
        if presse_papiers.text() != texte:  # bloqué par un autre logiciel
            poser(self.message, "Le texte n'a pas pu être copié. Réessaie.")
            return
        nombre = len(texte.split())
        mots = "1 mot" if nombre == 1 else f"{nombre} mots"
        poser(self.message, f"Texte copié ({mots}). Colle-le avec Ctrl+V.")

    def _lecture_ratee(self, detail):
        self.bouton_texte.setEnabled(True)
        poser(self.message, f"La lecture du texte a échoué. {detail}")

    def _ouvrir_apercu(self, image):
        from apercu import Apercu

        date = self.date

        def enregistrer(finale):
            chemin = enregistrer_sur_bureau(finale, date)
            poser(self.message, f"Enregistrée sur le Bureau : {chemin.name}")

        def fermee(enregistree):
            self.apercus.remove(apercu)
            apercu.deleteLater()
            if not enregistree:
                poser(self.message, "Capture annulée")

        # L'aperçu ne bloque pas la fenêtre principale : un call peut être en cours.
        apercu = Apercu(image, enregistrer)
        apercu.fermee.connect(fermee)
        self.apercus.append(apercu)
        poser(self.message, "Capture ouverte dans l'aperçu")
        apercu.ouvrir(self.window().screen())
