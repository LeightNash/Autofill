"""Enregistrement d'un écran avec FFmpeg.

L'heure de chaque image est comptée depuis le début de l'audio : image et son
partagent donc la même ligne de temps. Si la capture s'interrompt (écran verrouillé,
par exemple), elle est relancée dans un nouveau morceau.
"""

import ctypes
import subprocess
import tempfile
import time
from ctypes import wintypes
from typing import NamedTuple

from montage import trouver_ffmpeg

IMAGES_PAR_SECONDE = 30  # valeur par défaut, modifiable dans les réglages
# La méthode de secours (gdigrab + processeur) reste toujours à 30 : réglée sur 60,
# elle n'a tenu qu'environ 46 images par seconde en 1920x1080 (mesuré le 20/12/2026).
IMAGES_SECOURS_MAX = 30
RETARD_IMAGE = 0.04  # retard moyen mesuré entre l'écran et sa capture, en secondes
COULEURS = (
    "crop=trunc(iw/2)*2:trunc(ih/2)*2,"
    "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
)
DUREE_MIN = 3  # un morceau plus court que cela (en secondes) est considéré comme raté


class Qualite(NamedTuple):
    cq: int  # carte graphique (NVENC) : plus petit = plus net et plus lourd
    crf: int  # même chose pour la méthode de secours (libx264)
    debit_max: int  # plafond, en mégabits par seconde


QUALITES = {
    "leger": Qualite(32, 30, 8),
    "normal": Qualite(28, 26, 12),
    "haute": Qualite(23, 21, 20),
}


class Ecran(NamedTuple):
    numero: int  # 1, 2... comme dans les paramètres d'affichage de Windows
    nom: str  # nom interne de Windows, par exemple \\.\DISPLAY1
    x: int
    y: int
    largeur: int
    hauteur: int
    principal: bool


class _InfosMoniteur(ctypes.Structure):
    _fields_ = [
        ("taille", wintypes.DWORD),
        ("zone", wintypes.RECT),
        ("zone_utile", wintypes.RECT),
        ("options", wintypes.DWORD),
        ("nom", wintypes.WCHAR * 32),
    ]


def lister_ecrans():
    """Écrans branchés, dans l'ordre de leur numéro."""
    user32 = ctypes.WinDLL("user32")
    trouves = []

    @ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        wintypes.HANDLE,
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.RECT),
        wintypes.LPARAM,
    )
    def ajouter(moniteur, _contexte, _zone, _donnee):
        infos = _InfosMoniteur()
        infos.taille = ctypes.sizeof(infos)
        if user32.GetMonitorInfoW(wintypes.HANDLE(moniteur), ctypes.byref(infos)):
            z = infos.zone
            trouves.append(
                (infos.nom, z.left, z.top, z.right - z.left, z.bottom - z.top)
                + (bool(infos.options & 1),)
            )
        return True

    user32.EnumDisplayMonitors(None, None, ajouter, 0)
    trouves.sort(key=lambda e: (len(e[0]), e[0]))  # DISPLAY2 avant DISPLAY10
    return [Ecran(i, *e) for i, e in enumerate(trouves, 1)]


class _DescriptionSortie(ctypes.Structure):
    _fields_ = [
        ("nom", wintypes.WCHAR * 32),
        ("zone", wintypes.RECT),
        ("active", wintypes.BOOL),
        ("rotation", wintypes.UINT),
        ("moniteur", wintypes.HANDLE),
    ]


def _methode(objet, position, *types):
    """Accède à une méthode d'un objet COM de Windows par sa position."""
    table = ctypes.cast(objet, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)
    return lambda *a: prototype(table[position])(objet, *a)


def numero_ddagrab(ecran):
    """Numéro de l'écran pour ddagrab, ou None s'il est introuvable."""
    iid_fabrique = (ctypes.c_ubyte * 16).from_buffer_copy(
        bytes.fromhex("78ae0a776ff2ba4da829253c83d1b387")  # IDXGIFactory1
    )
    pointeur = ctypes.POINTER(ctypes.c_void_p)
    fabrique, carte = ctypes.c_void_p(), ctypes.c_void_p()
    creer = ctypes.WinDLL("dxgi").CreateDXGIFactory1
    if creer(ctypes.byref(iid_fabrique), ctypes.byref(fabrique)) != 0:
        return None
    try:
        enumerer = _methode(fabrique, 7, wintypes.UINT, pointeur)
        if enumerer(0, ctypes.byref(carte)) != 0:
            return None
        try:
            numero = 0
            while True:
                sortie = ctypes.c_void_p()
                enumerer = _methode(carte, 7, wintypes.UINT, pointeur)
                if enumerer(numero, ctypes.byref(sortie)) != 0:
                    return None
                infos = _DescriptionSortie()
                _methode(sortie, 7, ctypes.c_void_p)(ctypes.byref(infos))
                _methode(sortie, 2)()  # libère l'objet
                if infos.active and infos.nom == ecran.nom:
                    return numero
                numero += 1
        finally:
            _methode(carte, 2)()
    finally:
        _methode(fabrique, 2)()


def _creer_groupe():
    """Groupe Windows qui ferme FFmpeg si l'application s'arrête brutalement."""
    k = ctypes.WinDLL("kernel32")
    k.CreateJobObjectW.restype = wintypes.HANDLE
    groupe = wintypes.HANDLE(k.CreateJobObjectW(None, None))
    limites = ctypes.create_string_buffer(144)
    limites[16:20] = (0x2000).to_bytes(4, "little")  # KILL_ON_JOB_CLOSE
    k.SetInformationJobObject(groupe, 9, limites, 144)
    return groupe


def _recettes(ecran, images, qualite, souris):
    """Méthodes de capture, de la meilleure à la plus compatible.

    Chacune : (nom, images par seconde, entrée, filtre, sortie).
    """
    recettes = []
    q = QUALITES[qualite]
    souris = int(souris)
    numero = numero_ddagrab(ecran)
    if numero is not None:
        recettes.append(
            (
                "ddagrab",
                images,
                ["-f", "lavfi", "-i"]
                + [f"ddagrab=output_idx={numero}:framerate={images}"
                   f":draw_mouse={souris}"],
                "setpts={temps},hwdownload,format=bgra," + COULEURS,
                ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", str(q.cq)]
                + ["-b:v", "0", "-maxrate", f"{q.debit_max}M"]
                + ["-bufsize", f"{q.debit_max * 2}M", "-bf", "0"],
            )
        )
    images = min(images, IMAGES_SECOURS_MAX)
    recettes.append(
        (
            "gdigrab",
            images,
            ["-f", "gdigrab", "-framerate", str(images), "-draw_mouse", str(souris)]
            + ["-offset_x", str(ecran.x), "-offset_y", str(ecran.y)]
            + ["-video_size", f"{ecran.largeur}x{ecran.hauteur}", "-i", "desktop"],
            "setpts={temps}," + COULEURS,
            ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(q.crf)]
            + ["-bf", "0"],
        )
    )
    return recettes


class CaptureEcran:
    def __init__(
        self, dossier, ecran, images=IMAGES_PAR_SECONDE, qualite="normal", souris=True
    ):
        self.dossier = dossier
        self.recettes = _recettes(ecran, images, qualite, souris)
        self.recette = 0
        self.morceaux = []  # (fichier, heure de début depuis le début, méthode)
        self.essais = 0
        self.processus = None
        self.arret = False
        self.prochain_essai = 0.0
        self.groupe = _creer_groupe()

    def demarrer(self, debut):
        """`debut` : valeur de time.perf_counter() au début de l'audio."""
        self.debut = debut
        self._lancer()

    def _lancer(self):
        maintenant = time.perf_counter()
        # Le premier morceau réussi couvre tout depuis le début de l'audio.
        self.zero = maintenant - self.debut if self.morceaux else 0.0
        self.lance_a = maintenant
        zero_us = time.time_ns() // 1000 - round(
            (maintenant - self.debut - self.zero - RETARD_IMAGE) * 1_000_000
        )
        temps = (
            f"'if(eq(N,0),st(0,RTCTIME-{zero_us}));"
            "PTS-STARTPTS+ld(0)/(TB*1000000)'"
        )
        self.methode, images, entree, filtre, sortie = self.recettes[self.recette]
        self.essais += 1
        self.fichier = self.dossier / f"video_{self.essais}.mkv"
        self.erreurs = tempfile.TemporaryFile()
        self.processus = subprocess.Popen(
            [trouver_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", *entree]
            + ["-vf", filtre.format(temps=temps), "-fps_mode", "cfr"]
            + ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
            + ["-r", str(images), "-g", str(images * 2)]
            # Écrit sur le disque chaque seconde, pour ne rien perdre en cas de coupure.
            + [*sortie, "-cluster_time_limit", "1000", "-flush_packets", "1"]
            + [str(self.fichier)],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=self.erreurs,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        ctypes.windll.kernel32.AssignProcessToJobObject(
            self.groupe, wintypes.HANDLE(int(self.processus._handle))
        )

    def surveiller(self):
        """À appeler régulièrement. Relance la capture si elle s'est arrêtée.

        Renvoie True si l'écran est en train d'être enregistré.
        """
        if self.processus is not None:
            if self.processus.poll() is None:
                return True
            self._clore()
            self.prochain_essai = time.perf_counter() + 1
        if time.perf_counter() >= self.prochain_essai:
            self._lancer()
        return False

    def _clore(self):
        """Range le morceau terminé, ou passe à la méthode suivante s'il est raté."""
        duree = time.perf_counter() - self.lance_a
        self.processus.stdin.close()
        self.processus = None
        self.erreurs.seek(0)
        if message := self.erreurs.read().decode("utf-8", "replace").strip():
            print(f"Capture {self.methode} : {message[-500:]}")
        self.erreurs.close()
        reussi = self.fichier.exists() and self.fichier.stat().st_size > 0
        if reussi and (duree >= DUREE_MIN or self.arret):
            self.morceaux.append((self.fichier, self.zero, self.methode))
        else:
            self.fichier.unlink(missing_ok=True)
            self.recette = (self.recette + 1) % len(self.recettes)

    def arreter(self):
        """Termine la capture et renvoie les morceaux enregistrés."""
        self.arret = True
        if self.processus is not None:
            try:
                self.processus.communicate(b"q", timeout=15)
            except (subprocess.TimeoutExpired, OSError):
                self.processus.kill()
                self.processus.wait()
            self._clore()
        ctypes.windll.kernel32.CloseHandle(self.groupe)
        return self.morceaux
