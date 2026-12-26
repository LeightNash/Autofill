"""Création du MP3 ou du MP4 final avec FFmpeg."""

import os
import shutil
import subprocess
import wave
from pathlib import Path

GAIN_MAX = 4.0  # une piste faible est amplifiée au maximum 4 fois
PIC_VISE = 0.7  # volume maximal visé pour chaque piste


class ErreurMontage(Exception):
    """FFmpeg est absent ou n'a pas pu créer le fichier."""


def trouver_ffmpeg():
    prive = Path(__file__).parent / "ffmpeg" / "ffmpeg.exe"  # posé par l'installateur
    if prive.exists():
        return str(prive)
    liens = Path(os.environ.get("LOCALAPPDATA", ""), "Microsoft/WinGet/Links/ffmpeg.exe")
    chemin = shutil.which("ffmpeg") or (str(liens) if liens.exists() else None)
    if not chemin:
        raise ErreurMontage("FFmpeg est introuvable sur ce PC.")
    return chemin


def lancer_ffmpeg(arguments):
    resultat = subprocess.run(
        [trouver_ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
        + [str(a) for a in arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if resultat.returncode:
        raise ErreurMontage(f"FFmpeg a échoué : {resultat.stderr.strip()[-500:]}")


def gain(chemin):
    """Amplification à appliquer pour que la piste soit bien audible."""
    import numpy as np  # chargé ici pour que la fenêtre s'ouvre vite

    pic = 0
    with wave.open(str(chemin), "rb") as w:
        while donnees := w.readframes(w.getframerate() * 10):
            son = np.frombuffer(donnees, dtype=np.int16).astype(np.int32)
            pic = max(pic, int(np.abs(son).max()))
    if pic == 0:
        return 1.0
    return min(max(PIC_VISE * 32768 / pic, 1.0), GAIN_MAX)


def filtre_mixage(son_pc, micro):
    """Filtre FFmpeg qui mélange les entrées 0 (PC) et 1 (micro) dans [son]."""
    format_commun = "aresample=48000,aformat=channel_layouts=stereo"
    return (
        f"[0:a]{format_commun},volume={gain(son_pc):.2f}[a];"
        f"[1:a]{format_commun},volume={gain(micro):.2f}[b];"
        "[a][b]amix=inputs=2:duration=longest:normalize=0,"
        "alimiter=limit=0.95:level=0[son]"
    )


def creer_mp3(son_pc, micro, sortie):
    # On écrit d'abord un fichier provisoire : un MP3 présent est donc un MP3 complet.
    provisoire = Path(sortie).with_suffix(".tmp")
    try:
        lancer_ffmpeg(
            ["-i", son_pc, "-i", micro, "-filter_complex", filtre_mixage(son_pc, micro)]
            + ["-map", "[son]", "-c:a", "libmp3lame", "-b:a", "160k", "-f", "mp3"]
            + [provisoire]
        )
        provisoire.replace(sortie)
    finally:
        provisoire.unlink(missing_ok=True)


def extraire_son(source, sortie):
    """Copie le son d'un MP3, MP4... en WAV mono et renvoie sa durée en secondes."""
    # « file » seul : un fichier piégé ne peut pas faire ouvrir une adresse Internet.
    entree = ["-protocol_whitelist", "file", "-i", source]
    try:
        lancer_ffmpeg(
            [*entree, "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000"]
            + ["-c:a", "pcm_s16le", "-f", "wav", sortie]
        )
    except ErreurMontage as e:
        if "matches no streams" in str(e):
            raise ErreurMontage("Ce fichier ne contient pas de son.") from e
        raise ErreurMontage(
            "Ce fichier n'a pas pu être lu. Il est abîmé, ou ce n'est pas un fichier "
            "audio ou vidéo."  # le détail de FFmpeg va dans journal.txt
        ) from e
    with wave.open(str(sortie), "rb") as w:
        duree = w.getnframes() / w.getframerate()
    if duree < 0.1:
        raise ErreurMontage("Ce fichier ne contient pas de son.")
    return duree


def _taille_video(chemin):
    resultat = subprocess.run(
        [str(Path(trouver_ffmpeg()).with_name("ffprobe.exe")), "-v", "error"]
        + ["-select_streams", "v:0", "-show_entries", "stream=width,height"]
        + ["-of", "csv=p=0:s=x", str(chemin)],
        capture_output=True,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return resultat.stdout.strip()


def _ligne_concat(chemin, duree):
    """Ligne de la liste FFmpeg. « file: » et le chemin complet sont nécessaires :
    sinon, FFmpeg coupe le chemin au premier # d'un nom de dossier."""
    chemin = str(Path(chemin).absolute()).replace("'", r"'\''")
    return f"file 'file:{chemin}'\nduration {duree:.6f}\n"


def creer_mp4(morceaux, son_pc, micro, sortie, duree):
    """Assemble la vidéo et l'audio mixé.

    `morceaux` : [(fichier, heure de début en secondes, méthode de capture), ...].
    """
    tailles = [_taille_video(fichier) for fichier, _, _ in morceaux]
    valides = [(m, t) for m, t in zip(morceaux, tailles) if t]
    if not valides:
        raise ErreurMontage("Aucune image n'a été enregistrée.")
    debuts = [0.0] + [m[1] for m, _ in valides[1:]] + [duree]
    durees = [max(b - a, 0.001) for a, b in zip(debuts, debuts[1:])]

    provisoire = Path(sortie).with_suffix(".tmp")
    liste = provisoire.with_suffix(".liste")
    audio = filtre_mixage(son_pc, micro)
    entrees = ["-i", son_pc, "-i", micro]
    try:
        if len({(m[2], t) for m, t in valides}) == 1:
            # Cas normal : la vidéo est copiée telle quelle, c'est rapide.
            liste.write_text(
                "".join(
                    _ligne_concat(m[0], d) for (m, _), d in zip(valides, durees)
                ),
                encoding="utf-8",
            )
            entrees += ["-f", "concat", "-safe", "0", "-i", liste]
            filtre, image = audio, ["-map", "2:v", "-c:v", "copy"]
        else:
            # Les morceaux diffèrent : il faut les remettre au même format.
            largeur, hauteur = valides[0][1].split("x")
            etapes = []
            for i, ((m, _), d) in enumerate(zip(valides, durees)):
                entrees += ["-i", m[0]]
                etapes.append(
                    f"[{i + 2}:v]scale={largeur}:{hauteur}:"
                    "force_original_aspect_ratio=decrease,"
                    f"pad={largeur}:{hauteur}:-1:-1,setsar=1,format=yuv420p,"
                    f"tpad=stop_mode=clone:stop_duration={d:.3f},"
                    f"trim=duration={d:.3f},setpts=PTS-STARTPTS[v{i}]"
                )
            noms = "".join(f"[v{i}]" for i in range(len(valides)))
            etapes.append(f"{noms}concat=n={len(valides)}:v=1:a=0[image]")
            filtre = ";".join([audio, *etapes])
            image = ["-map", "[image]", "-c:v", "libx264", "-preset", "veryfast"]
        lancer_ffmpeg(
            [*entrees, "-filter_complex", filtre, *image, "-map", "[son]"]
            + ["-c:a", "aac", "-b:a", "160k", "-t", f"{duree:.3f}"]
            + ["-movflags", "+faststart", "-f", "mp4", provisoire]
        )
        provisoire.replace(sortie)
    finally:
        provisoire.unlink(missing_ok=True)
        liste.unlink(missing_ok=True)
