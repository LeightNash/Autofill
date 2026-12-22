"""Transcription locale des deux pistes avec faster-whisper.

Le modèle est téléchargé une seule fois dans le dossier "modeles". Ensuite, tout
fonctionne sans Internet.
"""

import os
from importlib.util import find_spec
from pathlib import Path

os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"


def _declarer_dll_nvidia():
    """Indique à Windows où trouver les bibliothèques NVIDIA installées avec pip."""
    import site

    for base in site.getsitepackages():
        for dossier in Path(base, "nvidia").glob("*/bin"):
            os.add_dll_directory(str(dossier))
            os.environ["PATH"] = f"{dossier}{os.pathsep}{os.environ['PATH']}"


_declarer_dll_nvidia()

import numpy as np  # noqa: E402
from faster_whisper import WhisperModel, download_model  # noqa: E402

NOM_MODELE = "large-v3-turbo"
DOSSIER_MODELE = Path(__file__).parent / "modeles" / NOM_MODELE
PAUSE = 0.8  # secondes de silence qui séparent deux phrases


def acceleration_installee():
    """Les bibliothèques NVIDIA sont une option de l'installateur."""
    return find_spec("nvidia") is not None


def modele_present():
    return (DOSSIER_MODELE / "model.bin").exists()


def telecharger_modele():
    if not modele_present():
        download_model(NOM_MODELE, output_dir=str(DOSSIER_MODELE))


class Transcripteur:
    """Utilise la carte graphique, ou le processeur si elle ne fonctionne pas."""

    def __init__(self, signaler=print):
        self.signaler = signaler  # reçoit le message si on passe sur le processeur
        telecharger_modele()
        if not acceleration_installee():  # choix fait à l'installation : pas une panne
            self._charger_processeur()
            return
        try:
            self.modele = WhisperModel(
                str(DOSSIER_MODELE), device="cuda", compute_type="float16"
            )
            # Certaines bibliothèques ne sont chargées qu'au premier calcul.
            segments, _ = self.modele.transcribe(
                np.zeros(16000, dtype=np.float32), language="fr"
            )
            list(segments)
            self.appareil = "carte graphique"
        except (RuntimeError, ValueError, OSError) as e:
            self._passer_au_processeur(e)

    def _passer_au_processeur(self, raison):
        self.signaler(
            "La carte graphique n'est pas utilisable. La transcription se fait sur le "
            f"processeur, ce sera plus lent. Détail : {raison}"
        )
        self._charger_processeur()

    def _charger_processeur(self):
        self.modele = None  # libère la mémoire de la carte graphique
        self.modele = WhisperModel(
            str(DOSSIER_MODELE), device="cpu", compute_type="int8"
        )
        self.appareil = "processeur"

    def transcrire(self, chemin, langue, progression=lambda fraction: None):
        """Renvoie les mots d'une piste : [(début, fin, texte), ...]."""
        try:
            return self._transcrire(chemin, langue, progression)
        except RuntimeError as e:
            if self.appareil == "processeur":
                raise
            self._passer_au_processeur(e)
            return self._transcrire(chemin, langue, progression)

    def _transcrire(self, chemin, langue, progression):
        segments, infos = self.modele.transcribe(
            str(chemin),
            language=langue,
            vad_filter=True,
            word_timestamps=True,
            condition_on_previous_text=False,  # évite les répétitions en boucle
        )
        mots = []
        for segment in segments:
            mots.extend((m.start, m.end, m.word) for m in segment.words or [])
            progression(min(segment.end / infos.duration, 1.0))
        progression(1.0)
        return mots


def _couper_aux_pauses(mots):
    """Regroupe les mots en phrases, coupées quand la personne s'arrête de parler."""
    phrases = []
    for debut, fin, texte in mots:
        if phrases and debut - phrases[-1][1] <= PAUSE:
            phrases[-1] = (phrases[-1][0], fin, phrases[-1][2] + texte)
        else:
            phrases.append((debut, fin, texte))
    return [(d, f, t.strip()) for d, f, t in phrases if t.strip()]


def fusionner(pistes):
    """Mélange les pistes {nom: mots} dans l'ordre et regroupe par personne."""
    tout = sorted(
        (debut, nom, texte)
        for nom, mots in pistes.items()
        for debut, _, texte in _couper_aux_pauses(mots)
    )
    prises = []
    for _, nom, texte in tout:
        if prises and prises[-1][0] == nom:
            prises[-1][1] += " " + texte
        else:
            prises.append([nom, texte])
    return prises


def formater_duree(secondes):
    minutes, s = divmod(round(secondes), 60)
    heures, m = divmod(minutes, 60)
    if heures:
        return f"{heures} h {m:02d} min {s:02d} s"
    return f"{m} min {s:02d} s" if m else f"{s} s"


def ecrire_fichier(chemin, prises, date, duree, participants):
    lignes = [
        f"{date:%d/%m/%Y}, {date:%Hh%M}, durée {formater_duree(duree)}, "
        f"{participants} participants"
    ]
    lignes += [f"{nom} : {texte}" for nom, texte in prises]
    if not prises:
        lignes.append("(Aucune parole détectée)")
    _ecrire(chemin, lignes)


def paragraphes(mots):
    """Découpe un texte sans nom de personne, à une pause, tous les 400 caractères."""
    resultat = []
    for _, _, texte in _couper_aux_pauses(mots):
        if resultat and len(resultat[-1]) < 400:
            resultat[-1] += " " + texte
        else:
            resultat.append(texte)
    return resultat


def ecrire_texte_fichier(chemin, source, date, duree, intervenants):
    """Texte d'un fichier déjà existant. `intervenants` : {nom: mots}."""
    lignes = [
        f"{source.name}, durée {formater_duree(duree)}, "
        f"transcrit le {date:%d/%m/%Y} à {date:%Hh%M}"
    ]
    if len(intervenants) > 1:
        lignes += [f"{nom} : {texte}" for nom, texte in fusionner(intervenants)]
    else:
        lignes += [p for mots in intervenants.values() for p in paragraphes(mots)]
    if len(lignes) == 1:
        lignes.append("(Aucune parole détectée)")
    _ecrire(chemin, lignes)


def _ecrire(chemin, lignes):
    # utf-8-sig : les accents s'affichent bien, même dans un vieux Bloc-notes.
    Path(chemin).write_text("\n".join(lignes) + "\n", encoding="utf-8-sig")
