"""Langue de l'interface : français ou anglais.

Le code écrit tous ses textes en français. `poser` les affiche dans la langue choisie et
les retient, pour pouvoir les traduire de nouveau si l'on change de langue.
"""

import re
from functools import lru_cache

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QTranslator
from PySide6.QtWidgets import QApplication

# {…} remplace une partie variable, traduite elle aussi si elle figure dans la liste.
ANGLAIS = {
    # Fenêtre principale
    "Enregistrement": "Recording",
    "Prêt à enregistrer": "Ready to record",
    "Son du PC": "PC sound",
    "Micro": "Microphone",
    "Aucun périphérique trouvé": "No device found",
    "Coupe ou remet ce son dans l'enregistrement.":
        "Turns this sound off or on in the recording.",
    "Enregistrer l'audio (MP3)": "Record audio (MP3)",
    "Enregistrer avec l'écran (MP4)": "Record with screen (MP4)",
    "Arrêter": "Stop",
    "Ouvrir le dossier": "Open the folder",
    "Ouvrir le dossier des enregistrements": "Open the recordings folder",
    "Écran {n}": "Screen {n}",
    "Écran {n} (principal)": "Screen {n} (main)",
    "Enregistrement du son en cours": "Recording sound",
    "Enregistrement de l'écran {n} et du son en cours": "Recording screen {n} and sound",
    "Création du MP3...": "Creating the MP3...",
    "Création du MP4...": "Creating the MP4...",
    "Transcription en cours...": "Transcribing...",
    "Enregistrement sauvegardé": "Recording saved",
    "Enregistrement sauvegardé (transcription non installée)":
        "Recording saved (transcription not installed)",
    "Enregistrement et transcription terminés": "Recording and transcript done",
    "Une erreur est survenue": "An error occurred",
    "Un enregistrement est en cours. Clique d'abord sur Arrêter.":
        "A recording is in progress. Click Stop first.",
    "Un traitement est en cours. Quitter quand même ?\n"
    "Les fichiers déjà créés seront conservés.":
        "Work is still in progress. Quit anyway?\nFiles already created will be kept.",
    "Un enregistrement ou un traitement est en cours. Réessaie quand il sera fini.":
        "A recording or other work is in progress. Try again when it is finished.",
    # Transcrire un fichier
    "Transcrire un fichier": "Transcribe a file",
    "MP3, MP4... Choisis un fichier, ou glisse-le dans cette fenêtre.":
        "MP3, MP4... Choose a file, or drag it into this window.",
    "Glisse un fichier MP3 ou MP4 ici": "Drag an MP3 or MP4 file here",
    "Parcourir...": "Browse...",
    "Choisir un fichier à transcrire": "Choose a file to transcribe",
    "Audio et vidéo": "Audio and video",
    "Tous les fichiers": "All files",
    "Personnes qui parlent": "People speaking",
    "La séparation des voix n'est pas installée : le texte ne dira pas qui "
    "parle. Pour l'ajouter : Réglages (⚙), « Ajouter une option ».":
        "Telling voices apart is not installed: the text will not say who is "
        "speaking. To add it: Settings (⚙), “Add an option”.",
    "Transcrire": "Transcribe",
    "Transcription du fichier en cours...": "Transcribing the file...",
    "Transcription du fichier terminée": "File transcript done",
    "La transcription n'est pas installée. Veux-tu l'ajouter ?":
        "Transcription is not installed. Do you want to add it?",
    # Options
    "Options installées": "Installed options",
    "Ajouter une option...": "Add an option...",
    "Aucune": "None",
    "Carte NVIDIA": "NVIDIA card",
    "Séparation des voix": "Telling voices apart",
    "Autofill va se fermer, puis une fenêtre te proposera les options avec leur "
    "poids. Il se rouvrira à la fin. Continuer ?":
        "Autofill will close, then a window will offer the options with their size. "
        "It will open again at the end. Continue?",
    "L'installateur ne s'est pas ouvert. Détail : {e}":
        "The installer did not open. Details: {e}",
    "{e}\nTon fichier n'a pas été modifié.": "{e}\nYour file has not been changed.",
    "Ce fichier ne contient pas de son.": "This file has no sound.",
    "Ce fichier n'a pas pu être lu. Il est abîmé, ou ce n'est pas un fichier "
    "audio ou vidéo.":
        "This file could not be read. It is damaged, or it is not an audio or video file.",
    "La séparation des voix a échoué : le texte ne dit pas qui parle. Détail : {e}":
        "Telling voices apart failed: the text does not say who is speaking. Details: {e}",
    "Choisir un périphérique": "Choose a device",
    "{e}\n\nChoisis un autre périphérique :": "{e}\n\nChoose another device:",
    "{e}\n\nAucun périphérique utilisable n'a été trouvé.":
        "{e}\n\nNo usable device was found.",
    # Questions après l'enregistrement
    "Transcription": "Transcript",
    "Voulez-vous transcrire cet enregistrement ?": "Transcribe this recording?",
    "Langue": "Language",
    "Français": "French",
    "Anglais": "English",
    "Participants, vous compris": "Participants, including you",
    "Le modèle de reconnaissance des voix n'est pas installé. Toutes les "
    "autres personnes seront notées « Intervenant 1 ». Pour l'installer : "
    "Réglages (⚙), « Ajouter une option ».":
        "The voice recognition model is not installed. Everyone else will be labelled "
        "“Intervenant 1”. To install it: Settings (⚙), “Add an option”.",
    "Oui, transcrire": "Yes, transcribe",
    "Non": "No",
    # Réglages
    "Réglages": "Settings",
    "Thème": "Theme",
    "Moderne": "Modern",
    "Webcore": "Webcore",
    "Le nouveau thème s'affichera au prochain lancement d'Autofill. Relancer maintenant ?":
        "The new theme will show the next time Autofill starts. Restart now?",
    "Le nouveau thème s'affichera quand le traitement en cours sera fini et "
    "qu'Autofill sera relancé.":
        "The new theme will show once the current task is done and Autofill restarts.",
    "Images par seconde": "Frames per second",
    "Qualité vidéo": "Video quality",
    "Léger": "Light",
    "Normal": "Normal",
    "Haute": "High",
    "Souris visible dans la vidéo": "Show the mouse in the video",
    "Oui": "Yes",
    "Dossier d'enregistrement": "Recordings folder",
    "Changer...": "Change...",
    "Choisir le dossier d'enregistrement": "Choose the recordings folder",
    "Transcription après l'enregistrement": "Transcript after recording",
    "Demander": "Ask",
    "Toujours": "Always",
    "Jamais": "Never",
    "Aperçu après une capture": "Preview after a screenshot",
    "Les réglages s'appliquent au prochain enregistrement.":
        "Settings apply to the next recording.",
    "Valider": "OK",
    "Le dossier choisi est introuvable, j'enregistre dans le dossier habituel.":
        "The chosen folder was not found, saving to the usual folder.",
    # Alertes et erreurs
    "micro": "microphone",
    "son du PC": "PC sound",
    "{e} Arrête puis relance l'enregistrement.": "{e} Stop, then start recording again.",
    "L'écran n'est pas enregistré pour l'instant, je réessaie. "
    "L'audio continue normalement.":
        "The screen is not being recorded right now, retrying. Audio continues normally.",
    "Impossible de créer le dossier : {e}": "Could not create the folder: {e}",
    "Impossible de supprimer {nom} : {e}": "Could not delete {nom}: {e}",
    "Le son de Windows ne répond pas. Détail : {e}":
        "Windows audio is not responding. Details: {e}",
    "Impossible d'ouvrir : {nom}. Détail : {e}": "Could not open: {nom}. Details: {e}",
    "Impossible de démarrer : {nom}. Détail : {e}": "Could not start: {nom}. Details: {e}",
    "Écriture impossible ({nom}) : {e}": "Could not write ({nom}): {e}",
    "Le périphérique s'est arrêté ({nom} : {appareil}).":
        "The device stopped ({nom}: {appareil}).",
    "Le MP4 a échoué, j'ai créé un MP3. {e}": "The MP4 failed, so I created an MP3. {e}",
    "FFmpeg est introuvable sur ce PC.": "FFmpeg was not found on this PC.",
    "FFmpeg a échoué : {e}": "FFmpeg failed: {e}",
    "Aucune image n'a été enregistrée.": "No image was recorded.",
    "{e}\nLes pistes d'origine (WAV) sont conservées dans le dossier.":
        "{e}\nThe original tracks (WAV) are kept in the folder.",
    "La carte graphique n'est pas utilisable. La transcription se fait sur le "
    "processeur, ce sera plus lent. Détail : {e}":
        "The graphics card cannot be used. Transcribing on the processor instead, "
        "which is slower. Details: {e}",
    "La carte graphique n'est pas utilisable. La reconnaissance des voix se "
    "fait sur le processeur, ce sera plus lent. Détail : {e}":
        "The graphics card cannot be used. Recognising voices on the processor instead, "
        "which is slower. Details: {e}",
    "La reconnaissance des voix a échoué : les autres personnes sont "
    "toutes notées « Intervenant 1 ». Les pistes d'origine (WAV) "
    "sont conservées. Détail : {e}":
        "Voice recognition failed: everyone else is labelled “Intervenant 1”. "
        "The original tracks (WAV) are kept. Details: {e}",
    "Le modèle de reconnaissance des voix n'est pas installé.":
        "The voice recognition model is not installed.",
    "Arrêt inattendu.": "Unexpected stop.",
    "Erreur inattendue : {e}": "Unexpected error: {e}",
    # Capture d'écran
    "Capture": "Screenshot",
    "Zone": "Area",
    "Trace un rectangle à la souris. Échap pour annuler.":
        "Draw a rectangle with the mouse. Esc to cancel.",
    "L'image est enregistrée sur le Bureau": "The image is saved to the Desktop",
    "Enregistrée sur le Bureau : {nom}": "Saved to the Desktop: {nom}",
    "Capture ouverte dans l'aperçu": "Screenshot open in the preview",
    "Capture annulée": "Screenshot cancelled",
    "La capture a échoué. {e}": "The screenshot failed. {e}",
    "Windows a refusé la capture. Détail : {e}":
        "Windows refused the screenshot. Details: {e}",
    "Le dossier du Bureau est introuvable.": "The Desktop folder was not found.",
    "Impossible d'écrire l'image dans {dossier}.": "Could not write the image to {dossier}.",
    "L'écran {n} n'est pas branché.": "Screen {n} is not connected.",
    # SnipText
    "Entoure du texte à l'écran pour le copier.":
        "Draw around text on the screen to copy it.",
    "Lecture du texte...": "Reading the text...",
    "Aucun texte trouvé. Le presse-papiers n'a pas changé.":
        "No text found. The clipboard has not changed.",
    "Le texte n'a pas pu être copié. Réessaie.": "The text could not be copied. Try again.",
    "Texte copié (1 mot). Colle-le avec Ctrl+V.": "Text copied (1 word). Paste it with Ctrl+V.",
    "Texte copié ({n} mots). Colle-le avec Ctrl+V.":
        "Text copied ({n} words). Paste it with Ctrl+V.",
    "La lecture du texte a échoué. {e}": "Reading the text failed. {e}",
    "Il manque une bibliothèque. Détail : {e}": "A library is missing. Details: {e}",
    "Windows n'a aucune langue installée pour lire le texte.":
        "Windows has no language installed for reading text.",
    # Aperçu
    "Autofill : aperçu": "Autofill: preview",
    "Rogner": "Crop",
    "Dessin": "Draw",
    "Flèche": "Arrow",
    "Rectangle": "Rectangle",
    "Texte": "Text",
    "Défaire (Ctrl+Z)": "Undo (Ctrl+Z)",
    "Couleur": "Colour",
    "Rouge": "Red",
    "Jaune": "Yellow",
    "Vert": "Green",
    "Bleu": "Blue",
    "Noir": "Black",
    "Blanc": "White",
    "Autre...": "Other...",
    "Choisir une couleur": "Choose a colour",
    "Annuler": "Cancel",
    "Enregistrer sur le Bureau": "Save to Desktop",
    "L'enregistrement a échoué. {e}": "Saving failed. {e}",
    "Écris ici, puis Entrée": "Type here, then Enter",
    # Message suivi d'une autre ligne, par exemple le nom du dossier
    "{a}\n{b}": "{a}\n{b}",
}


def _motif(modele):
    morceaux = re.split(r"\{(\w+)\}", modele)
    return re.compile(
        "".join(
            f"(?P<{m}>.+?)" if n % 2 else re.escape(m) for n, m in enumerate(morceaux)
        ),
        re.DOTALL,
    )


# Les modèles les plus précis d'abord.
_MOTIFS = [
    (_motif(modele), traduction)
    for modele, traduction in sorted(
        ANGLAIS.items(), key=lambda c: -len(re.sub(r"\{\w+\}", "", c[0]))
    )
    if "{" in modele
]
_langue = "fr"
_traducteur_qt = None


def langue_actuelle():
    return _langue


def tr(texte):
    """Texte dans la langue choisie. Un texte inconnu reste tel quel."""
    return texte if _langue == "fr" else _en_anglais(texte)


@lru_cache(maxsize=500)
def _en_anglais(texte):
    if texte in ANGLAIS:
        return ANGLAIS[texte]
    for motif, traduction in _MOTIFS:
        if trouve := motif.fullmatch(texte):
            return traduction.format(
                **{nom: _en_anglais(v) for nom, v in trouve.groupdict().items()}
            )
    return texte


def poser(objet, texte, methode="setText"):
    """Affiche un texte français, traduit, et le retient pour un changement de langue."""
    objet.setProperty(f"fr_{methode}", texte)
    getattr(objet, methode)(tr(texte))
    return objet


def changer_langue(code):
    """Passe toutes les fenêtres ouvertes en français ("fr") ou en anglais ("en")."""
    global _langue, _traducteur_qt
    _langue = "en" if code == "en" else "fr"
    # Les boutons fournis par Qt (Oui, Annuler...) ont leur propre traduction.
    if _traducteur_qt is not None:
        QCoreApplication.removeTranslator(_traducteur_qt)
        _traducteur_qt = None
    if _langue == "fr":
        _traducteur_qt = QTranslator()
        dossier = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
        if _traducteur_qt.load("qtbase_fr", dossier):
            QCoreApplication.installTranslator(_traducteur_qt)
    for objet in QApplication.allWidgets():
        for nom in objet.dynamicPropertyNames():
            nom = bytes(nom).decode()
            if nom.startswith("fr_"):
                getattr(objet, nom[3:])(tr(objet.property(nom)))
