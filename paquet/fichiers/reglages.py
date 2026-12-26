"""Réglages de l'application, mémorisés dans reglages.ini."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSettings

RACINE = Path(__file__).parent
REGLAGES = RACINE / "reglages.ini"
DOSSIER_PAR_DEFAUT = RACINE / "Enregistrements"

# Dans l'ordre : « Thème 1 » (par défaut), « Thème 2 »... Chaque valeur enregistrée donne
# le style dessiné (theme_cyber.STYLE_ACTIF). Un nouveau thème s'ajoute à la fin.
THEMES = {"moderne": "classique", "webcore": "cyber"}

# Valeurs possibles. Toute autre valeur dans le fichier est remplacée par le défaut.
CHOIX = {
    "images_par_seconde": (30, 60),
    "qualite": ("leger", "normal", "haute"),
    "transcription": ("demander", "toujours", "jamais"),
    "transcription_langue": ("fr", "en"),
    "transcription_participants": tuple(range(2, 21)),
    "theme": tuple(THEMES),
}


@dataclass
class Reglages:
    """Les noms des champs sont ceux des clés dans reglages.ini."""

    images_par_seconde: int = 30
    qualite: str = "normal"
    souris: bool = True
    dossier: str = ""  # vide : le dossier « Enregistrements » de l'application
    transcription: str = "demander"
    transcription_langue: str = "fr"  # ces deux-là servent avec « toujours »
    transcription_participants: int = 2
    apercu: bool = True
    theme: str = "moderne"

    def dossier_introuvable(self):
        """True si un dossier a été choisi mais n'existe plus (clé USB retirée...)."""
        return bool(self.dossier) and not Path(self.dossier).is_dir()

    def dossier_enregistrements(self):
        """Dossier à utiliser : celui qui a été choisi s'il existe, sinon le défaut."""
        if not self.dossier or self.dossier_introuvable():
            return DOSSIER_PAR_DEFAUT
        return Path(self.dossier)


def ouvrir_reglages():
    return QSettings(str(REGLAGES), QSettings.IniFormat)


def lire():
    """Lit les réglages. Une valeur absente ou incorrecte prend sa valeur par défaut."""
    fichier = ouvrir_reglages()
    reglages = Reglages()
    for nom, defaut in vars(Reglages()).items():
        texte = str(fichier.value(nom, defaut)).strip()
        if isinstance(defaut, bool):
            valeur = {"true": True, "false": False}.get(texte.lower(), defaut)
        elif isinstance(defaut, int):
            valeur = int(texte) if texte.isdecimal() else defaut
        else:
            valeur = texte
        if nom in CHOIX and valeur not in CHOIX[nom]:
            valeur = defaut
        setattr(reglages, nom, valeur)
    return reglages


def ecrire(reglages):
    """Enregistre les réglages, sans toucher aux autres clés (la langue)."""
    fichier = ouvrir_reglages()
    for nom, valeur in vars(reglages).items():
        fichier.setValue(nom, valeur)
    fichier.sync()
