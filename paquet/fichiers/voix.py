"""Reconnaissance des voix (qui parle quand) avec pyannote, en local.

Le calcul se fait dans un programme séparé : les bibliothèques NVIDIA de pyannote et
celles de la transcription ne sont pas les mêmes et se gêneraient.

En ligne de commande :
    python voix.py installer               télécharge le modèle (une seule fois)
    python voix.py analyser fichier.wav 2  utilisé par l'application
"""

import json
import os
import subprocess
import sys
from pathlib import Path

DEPOT = "pyannote/speaker-diarization-community-1"
DOSSIER_MODELE = Path(__file__).parent / "modeles" / "voix"
MOTS_MIN = 3  # un changement de voix plus court, en pleine phrase, est ignoré
PAUSE = 0.8


class ErreurVoix(Exception):
    """La reconnaissance des voix n'a pas fonctionné."""


def modele_present():
    return (DOSSIER_MODELE / "complet").exists()


# Côté application


def reconnaitre(chemin, nombre, signaler, progression):
    """Renvoie les tours de parole : [(début, fin, voix), ...]."""
    if not modele_present():
        raise ErreurVoix("Le modèle de reconnaissance des voix n'est pas installé.")
    processus = subprocess.Popen(
        [sys.executable, __file__, "analyser", str(chemin), str(nombre)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    tours, derniere = None, ""
    try:
        for ligne in processus.stdout:
            genre, _, contenu = ligne.rstrip().partition("\t")
            if genre == "@PROGRES":
                progression(float(contenu))
            elif genre == "@ALERTE":
                signaler(contenu)
            elif genre == "@TOURS":
                tours = json.loads(contenu)
            elif ligne.strip():
                print(ligne.rstrip())
                derniere = ligne.strip()
        processus.wait()
    finally:
        if processus.poll() is None:  # l'utilisateur a quitté l'application
            processus.kill()
            processus.wait()
        processus.stdout.close()
    if processus.returncode or tours is None:
        raise ErreurVoix(derniere or "Arrêt inattendu.")
    return tours


def attribuer(mots, tours):
    """Répartit les mots [(début, fin, texte)] entre les voix.

    Renvoie {"Intervenant 1": mots, ...}, numérotés par ordre d'apparition.
    """
    if not tours:
        return {"Intervenant 1": mots}
    voix = [_voix_du_mot(debut, fin, tours) for debut, fin, _ in mots]
    for debut, fin in _phrases(mots):
        _lisser(voix, debut, fin)
    noms, resultat = {}, {}
    for mot, v in zip(mots, voix):
        nom = noms.setdefault(v, f"Intervenant {len(noms) + 1}")
        resultat.setdefault(nom, []).append(mot)
    return resultat


def _voix_du_mot(debut, fin, tours):
    """Voix qui couvre le mieux le mot, ou à défaut la plus proche."""

    def score(tour):
        commun = min(fin, tour[1]) - max(debut, tour[0])
        return commun  # négatif si le tour est à distance

    return max(tours, key=score)[2]


def _phrases(mots):
    """Découpe en phrases (ponctuation ou pause) : [(premier, dernier + 1), ...]."""
    debut = 0
    for i, mot in enumerate(mots):
        fin_phrase = mot[2].rstrip().endswith((".", "?", "!", "…"))
        if (
            i + 1 == len(mots)
            or fin_phrase
            or mots[i + 1][0] - mot[1] > PAUSE
        ):
            yield debut, i + 1
            debut = i + 1


def _lisser(voix, debut, fin):
    """Dans une phrase, rattache les changements très courts à la voix principale."""
    phrase = voix[debut:fin]
    principale = max(dict.fromkeys(phrase), key=phrase.count)
    i = debut
    while i < fin:
        j = i
        while j < fin and voix[j] == voix[i]:
            j += 1
        if j - i < MOTS_MIN:
            voix[i:j] = [principale] * (j - i)
        i = j


# Côté programme séparé


def _analyser(chemin, nombre):
    os.environ["PYANNOTE_METRICS_ENABLED"] = "false"  # aucune statistique envoyée
    os.environ["HF_HUB_OFFLINE"] = "1"
    import warnings
    import wave

    warnings.filterwarnings("ignore")  # torchcodec est inutile ici
    import numpy as np
    import torch
    from pyannote.audio import Pipeline

    with wave.open(chemin, "rb") as w:
        taux = w.getframerate()
        son = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        son = son.reshape(-1, w.getnchannels()).mean(axis=1, dtype=np.float32) / 32768
    audio = {"waveform": torch.from_numpy(son)[None], "sample_rate": taux}

    def envoyer(genre, contenu):
        print(f"@{genre}\t{contenu}", flush=True)

    avancement = 0.0

    def suivre(etape, _resultat, file=None, total=None, completed=None):
        nonlocal avancement
        if total and completed is not None:
            debut, part = {"segmentation": (0, 0.3), "embeddings": (0.3, 0.7)}.get(
                etape, (0, 0)
            )
            # max : la barre ne doit jamais reculer.
            avancement = max(avancement, debut + part * completed / total)
            envoyer("PROGRES", avancement)

    def calculer(appareil):
        analyse = Pipeline.from_pretrained(DOSSIER_MODELE)
        analyse.to(torch.device(appareil))
        return analyse(audio, num_speakers=nombre, hook=suivre)

    try:
        if torch.version.cuda is None:  # version processeur, choisie à l'installation
            resultat = calculer("cpu")
        elif not torch.cuda.is_available():
            raise RuntimeError("CUDA n'est pas disponible")
        else:
            resultat = calculer("cuda")
    except RuntimeError as e:
        raison = str(e).splitlines()[0]
        envoyer(
            "ALERTE",
            "La carte graphique n'est pas utilisable. La reconnaissance des voix se "
            f"fait sur le processeur, ce sera plus lent. Détail : {raison}",
        )
        resultat = calculer("cpu")

    tours = [
        (round(t.start, 3), round(t.end, 3), voix)
        for t, _, voix in resultat.exclusive_speaker_diarization.itertracks(
            yield_label=True
        )
    ]
    envoyer("TOURS", json.dumps(tours))


def _t(francais, anglais):
    """Texte dans la langue choisie par l'installateur."""
    return anglais if os.environ.get("AUTOFILL_LANGUE") == "en" else francais


def _demander_jeton():
    """Petite fenêtre de saisie : Ctrl+V y fonctionne, contrairement à la console."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit

    application = QApplication.instance() or QApplication([])  # noqa: F841
    message = (
        _t(
            "Colle ton jeton Hugging Face (Ctrl+V), puis clique sur OK.\n"
            "Il sert une seule fois et n'est pas enregistré.",
            "Paste your Hugging Face token (Ctrl+V), then click OK.\n"
            "It is used once and is not saved.",
        )
    )
    while True:
        jeton, valide = QInputDialog.getText(
            None,
            "Autofill",
            message,
            QLineEdit.Password,
            flags=Qt.WindowStaysOnTopHint,  # ne reste pas cachée derrière la console
        )
        if not valide:
            return None
        jeton = jeton.strip()
        if jeton.startswith("hf_") and jeton.isascii() and jeton[3:].isalnum():
            return jeton
        message = (
            _t(
                "Ce texte n'est pas un jeton : un jeton commence par « hf_ ».\n"
                "Copie-le de nouveau sur Hugging Face, puis colle-le ici (Ctrl+V).",
                "This text is not a token: a token starts with \"hf_\".\n"
                "Copy it again on Hugging Face, then paste it here (Ctrl+V).",
            )
        )


def _statut_http(erreur):
    """Cherche le code de réponse du site dans une erreur et dans ses causes."""
    while erreur is not None:
        reponse = getattr(erreur, "response", None)
        if reponse is not None:
            return reponse.status_code
        erreur = erreur.__cause__
    return None


def _installer():
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from huggingface_hub import snapshot_download

    print(_t("Installation du modèle de reconnaissance des voix.\n", "Installing the voice recognition model.\n"))
    print(_t("Une petite fenêtre s'ouvre pour coller ton jeton.", "A small window opens to paste your token."))
    jeton = _demander_jeton()
    if jeton is None:
        print(_t("\nInstallation annulée.", "\nInstallation cancelled."))
        return 1
    print(_t("\nTéléchargement en cours...", "\nDownloading..."))
    try:
        snapshot_download(DEPOT, local_dir=DOSSIER_MODELE, token=jeton)
    except Exception as e:
        statut = _statut_http(e)
        print(_t("\nLE TÉLÉCHARGEMENT A ÉCHOUÉ.", "\nTHE DOWNLOAD FAILED."))
        if statut == 401:
            print(_t("Le jeton n'est pas reconnu. Crée un nouveau jeton et réessaie.", "The token is not recognised. Create a new one and try again."))
        elif statut == 403:
            print(_t("Le jeton est reconnu, mais il n'a pas accès au modèle. Vérifie que", "The token is recognised but cannot access the model. Check that"))
            print(_t(f"tu as accepté les conditions sur https://huggingface.co/{DEPOT}", f"you accepted the terms on https://huggingface.co/{DEPOT}"))
            print(_t("et que le jeton est de type « Read ».", "and that the token is of type \"Read\"."))
        elif statut is None:
            print(_t("Hugging Face est injoignable. Vérifie ta connexion Internet.", "Hugging Face cannot be reached. Check your Internet connection."))
            print(_t(f"Détail : {type(e).__name__}", f"Details: {type(e).__name__}"))
        else:
            print(_t(f"Réponse inattendue de Hugging Face : code {statut}", f"Unexpected answer from Hugging Face: code {statut}"))
        return 1
    (DOSSIER_MODELE / "complet").touch()
    print(_t("\nLe modèle est installé.", "\nThe model is installed."))
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["installer"]:
        sys.exit(_installer())
    _analyser(sys.argv[2], int(sys.argv[3]))
