"""Utilisé par l'installateur, et utile après une modification.

    python installation/verifier.py modele   télécharge le modèle de transcription
    python installation/verifier.py test     vérifie que tout marche, sans rien enregistrer
"""

import os
import sys
import tempfile
import wave
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _t(francais, anglais):
    """Texte dans la langue choisie par l'installateur."""
    return anglais if os.environ.get("AUTOFILL_LANGUE") == "en" else francais


def telecharger_modele():
    """Comme transcription.telecharger_modele, mais avec une barre de progression."""
    import transcription

    if transcription.modele_present():
        return
    from faster_whisper.utils import _MODELS
    from huggingface_hub import snapshot_download

    snapshot_download(
        _MODELS[transcription.NOM_MODELE],
        local_dir=transcription.DOSSIER_MODELE,
        allow_patterns=[
            "config.json",
            "preprocessor_config.json",
            "model.bin",
            "tokenizer.json",
            "vocabulary.*",
        ],
    )


def ecrire_wav(chemin, secondes):
    import numpy as np

    t = np.arange(48000 * secondes) / 48000
    son = (np.sin(2 * np.pi * 440 * t) * 8000).astype(np.int16)
    with wave.open(str(chemin), "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", ""))
        w.writeframes(son.tobytes())


def verifier_fenetres():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    import app

    app.appliquer_theme(application)
    return _t("l'application se charge", "the app loads")


def verifier_ffmpeg():
    import montage

    with tempfile.TemporaryDirectory() as dossier:
        dossier = Path(dossier)
        ecrire_wav(dossier / "a.wav", 1)
        montage.creer_mp3(dossier / "a.wav", dossier / "a.wav", dossier / "a.mp3")
    return _t("création d'un MP3", "an MP3 was created")


def verifier_transcription():
    import app

    if not app.transcription_installee():
        return _t("non installée (facultatif)", "not installed (optional)")
    import transcription

    messages = []
    transcripteur = transcription.Transcripteur(signaler=messages.append)
    with tempfile.TemporaryDirectory() as dossier:
        son = Path(dossier) / "a.wav"
        ecrire_wav(son, 2)
        transcripteur.transcrire(son, "fr")
    if not transcription.acceleration_installee():
        return _t("sur le processeur", "on the processor")
    if messages:
        return _t(
            "sur le processeur, car la carte graphique n'a pas répondu. Mettre à jour "
            f"le pilote NVIDIA peut suffire. {messages[0]}",
            "on the processor, because the graphics card did not respond. Updating the "
            f"NVIDIA driver may be enough. {messages[0]}",
        )
    return _t("sur la carte graphique", "on the graphics card")


def verifier_voix():
    from importlib.util import find_spec

    import voix

    if not voix.modele_present() or find_spec("torch") is None:
        return _t("non installée (facultatif)", "not installed (optional)")
    messages = []
    with tempfile.TemporaryDirectory() as dossier:
        son = Path(dossier) / "a.wav"
        ecrire_wav(son, 12)
        voix.reconnaitre(son, 2, messages.append, lambda f: None)
    import torch

    return (
        _t("sur le processeur", "on the processor")
        if messages or torch.version.cuda is None
        else _t("sur la carte graphique", "on the graphics card")
    )


def verifier_audio():
    from capture_audio import noms_par_defaut

    noms = noms_par_defaut()
    manque = [n for n, v in (_t(("sortie audio", noms["pc"]), ("sound output", noms["pc"])), _t(("micro", noms["micro"]), ("microphone", noms["micro"]))) if not v]
    if manque:
        return _t(f"ATTENTION, rien de branché : {' et '.join(manque)}", f"WARNING, nothing connected: {', '.join(manque)}")
    return _t("sortie audio et micro trouvés", "sound output and microphone found")


def verifier_sniptext():
    from winrt.windows.media.ocr import OcrEngine

    if OcrEngine.try_create_from_user_profile_languages() is None:
        return _t("ATTENTION, Windows n'a pas de langue pour lire le texte (SnipText)", "WARNING, Windows has no language for reading text (SnipText)")
    return _t("lecture de texte disponible", "text reading available")


def tester():
    echecs = 0
    for nom, verification in (
        (_t("Fenêtres", "Windows"), verifier_fenetres),
        ("FFmpeg", verifier_ffmpeg),
        (_t("Son", "Sound"), verifier_audio),
        ("SnipText", verifier_sniptext),
        ("Transcription", verifier_transcription),
        (_t("Voix", "Voices"), verifier_voix),
    ):
        try:
            print(f"  [OK] {nom} : {verification()}", flush=True)
        except Exception as e:
            echecs += 1
            print(f"  [ECHEC] {nom} : {type(e).__name__} : {e}", flush=True)
    return 1 if echecs else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["modele"]:
        telecharger_modele()
    elif sys.argv[1:] == ["test"]:
        sys.exit(tester())
    else:
        sys.exit(__doc__)
