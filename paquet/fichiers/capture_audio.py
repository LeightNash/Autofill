"""Capture simultanée du son du PC et du micro dans deux fichiers WAV synchronisés.

Windows n'envoie rien sur la piste "son du PC" quand rien n'est joué. On note donc
l'heure d'arrivée de chaque morceau de son et on ajoute du silence là où il en manque,
pour que les deux pistes partagent la même ligne de temps.

numpy et pyaudiowpatch se chargent au premier usage : la fenêtre s'ouvre plus vite.
"""

import queue
import threading
import time
import wave
from collections import deque

OCTETS = 2  # son en 16 bits
ANTICIPATION = 0.5  # secondes d'attente avant d'écrire, pour lisser les retards
CLAQUEMENT = 0.05  # début du micro rendu muet : il claque quand il s'allume
TOLERANCE = 0.06  # écart (en secondes) à partir duquel on recale la piste


class ErreurCapture(Exception):
    """Un périphérique audio n'a pas pu être ouvert, ou l'écriture a échoué.

    `role` vaut "pc" ou "micro" quand choisir un autre périphérique peut aider.
    """

    def __init__(self, message, role=None):
        super().__init__(message)
        self.role = role


def en_stereo(donnees, canaux):
    """Ramène un son à plus de 2 canaux (casque 5.1 ou 7.1) en stéréo.

    Un WAV est limité à 4 Go, soit environ 1 h 30 en 7.1, contre 6 h en stéréo.
    """
    import numpy as np

    son = np.frombuffer(donnees, dtype=np.int16).reshape(-1, canaux).astype(np.float32)
    sortie = son[:, :2].copy()  # avant gauche, avant droit
    if canaux in (6, 8):  # 5.1 et 7.1 : centre, graves, puis paires gauche et droite
        sortie += 0.7 * son[:, 2:3]
        for n in range(4, canaux, 2):
            sortie += 0.7 * son[:, n : n + 2]
    else:
        sortie += 0.7 * son[:, 2:].mean(axis=1, keepdims=True)
    return np.clip(sortie, -32768, 32767).astype(np.int16).tobytes()


class Aligneur:
    """Place les morceaux de son sur la ligne de temps commune et comble les trous."""

    def __init__(self, ecrire, taux, canaux):
        self.ecrire = ecrire  # fonction qui reçoit des octets
        self.taux = taux
        self.octets_image = OCTETS * canaux
        self.attente = deque()  # (heure de fin estimée à l'arrivée, octets)
        self.ecrites = 0  # nombre d'images déjà écrites
        self.silence_ajoute = 0

    def ajouter(self, arrivee, donnees):
        """`arrivee` : secondes écoulées depuis le début de l'enregistrement."""
        self.attente.append((arrivee, donnees))
        while self.attente and arrivee - self.attente[0][0] > ANTICIPATION:
            self._ecrire_premier()

    def _ecrire_premier(self):
        # Un morceau peut arriver en retard, jamais en avance : parmi les morceaux
        # suivants, l'estimation la plus précoce de l'heure de début est la bonne.
        cumul = 0
        debut = float("inf")
        for arrivee, donnees in self.attente:
            cumul += len(donnees) // self.octets_image
            debut = min(debut, arrivee - cumul / self.taux)

        donnees = self.attente.popleft()[1]
        ecart = round(debut * self.taux) - self.ecrites
        if self.ecrites == 0 or abs(ecart) > TOLERANCE * self.taux:
            if ecart > 0:
                self._silence(ecart)
            elif ecart < 0:
                donnees = donnees[-ecart * self.octets_image:]
        self.ecrire(donnees)
        self.ecrites += len(donnees) // self.octets_image

    def _silence(self, images):
        self.silence_ajoute += images
        self.ecrites += images
        bloc = bytes(self.taux * self.octets_image)  # une seconde de silence
        while images > 0:
            n = min(images, self.taux)
            self.ecrire(bloc[: n * self.octets_image])
            images -= n

    def terminer(self, duree):
        """Écrit ce qui reste et complète la piste jusqu'à `duree` secondes."""
        while self.attente:
            self._ecrire_premier()
        manque = round(duree * self.taux) - self.ecrites
        if manque > 0:
            self._silence(manque)


class Piste:
    """Enregistre un périphérique dans un fichier WAV."""

    def __init__(self, audio, nom, appareil, chemin, muet=0.0):
        import pyaudiowpatch as pyaudio

        self.suite = (None, pyaudio.paContinue)  # réponse attendue par le système audio
        self.nom = nom
        self.appareil = appareil["name"]
        self.taux = int(appareil["defaultSampleRate"])
        self.canaux = int(appareil["maxInputChannels"])
        self.octets_muets = int(muet * self.taux) * OCTETS * self.canaux
        self.file = queue.Queue()
        self.debut = None
        self.erreur = None
        self.coupe = False  # True : la piste s'enregistre en silence
        self.niveau = 0.0  # volume récent, de 0 à 1, pour l'affichage
        self.flux = audio.open(
            format=pyaudio.paInt16,
            channels=self.canaux,
            rate=self.taux,
            input=True,
            input_device_index=appareil["index"],
            frames_per_buffer=self.taux // 50,
            stream_callback=self._recevoir,
            start=False,
        )
        self.wav = wave.open(str(chemin), "wb")
        canaux_wav = min(self.canaux, 2)
        self.wav.setnchannels(canaux_wav)
        self.wav.setsampwidth(OCTETS)
        self.wav.setframerate(self.taux)
        self.aligneur = Aligneur(self.wav.writeframes, self.taux, canaux_wav)
        self.ecrivain = threading.Thread(target=self._boucle, daemon=True)

    def _recevoir(self, donnees, _images, _temps, _etat):
        # Appelé par le système audio : on fait le strict minimum ici.
        self.file.put((time.perf_counter(), donnees))
        return self.suite

    def demarrer(self, debut):
        self.debut = debut
        self.ecrivain.start()
        self.flux.start_stream()

    def _boucle(self):
        try:
            import numpy as np  # déjà chargé par l'Enregistreur

            while (element := self.file.get()) is not None:
                heure, donnees = element
                if self.octets_muets > 0:
                    n = min(self.octets_muets, len(donnees))
                    donnees = bytes(n) + donnees[n:]
                    self.octets_muets -= n
                if self.canaux > 2:
                    donnees = en_stereo(donnees, self.canaux)
                if self.coupe:  # du silence de même durée garde les pistes synchronisées
                    donnees = bytes(len(donnees))
                self.aligneur.ajouter(heure - self.debut, donnees)
                son = np.frombuffer(donnees, dtype=np.int16).astype(np.int32)
                pic = int(np.abs(son).max()) / 32768 if son.size else 0.0
                self.niveau = max(pic, self.niveau * 0.9)
        except Exception as e:  # disque plein, par exemple
            self.erreur = e

    def arreter(self, duree):
        try:
            self.flux.close()
        except OSError:
            pass  # périphérique débranché : on garde ce qui a été capté
        if self.ecrivain.is_alive():
            self.file.put(None)
            self.ecrivain.join()
        try:
            if self.debut is not None and self.erreur is None:
                self.aligneur.terminer(duree)
        finally:
            self.wav.close()
        if self.erreur:
            raise ErreurCapture(f"Écriture impossible ({self.nom}) : {self.erreur}")


def appareil_par_defaut(audio, role):
    """Périphérique que Windows utilise pour "pc" ou "micro"."""
    if role == "pc":
        return audio.get_default_wasapi_loopback()
    import pyaudiowpatch as pyaudio

    wasapi = audio.get_host_api_info_by_type(pyaudio.paWASAPI)
    return audio.get_device_info_by_index(wasapi["defaultInputDevice"])


def noms_par_defaut():
    """Noms des périphériques par défaut : {"pc": nom, "micro": nom}, None si absent."""
    import pyaudiowpatch as pyaudio

    noms = {"pc": None, "micro": None}
    try:
        audio = pyaudio.PyAudio()
    except OSError:  # service audio de Windows arrêté
        return noms
    try:
        for role in noms:
            try:
                noms[role] = appareil_par_defaut(audio, role)["name"]
            except (OSError, LookupError, ValueError):
                pass  # aucun périphérique de ce type
    finally:
        audio.terminate()
    return noms


def lister_appareils(role):
    """Périphériques utilisables pour "pc" ou "micro" : [(nom, index), ...]."""
    import pyaudiowpatch as pyaudio

    audio = pyaudio.PyAudio()
    try:
        if role == "pc":
            appareils = list(audio.get_loopback_device_info_generator())
        else:
            wasapi = audio.get_host_api_info_by_type(pyaudio.paWASAPI)["index"]
            tous = map(audio.get_device_info_by_index, range(audio.get_device_count()))
            appareils = [
                a
                for a in tous
                if a["hostApi"] == wasapi
                and a["maxInputChannels"] > 0
                and not a.get("isLoopbackDevice")
            ]
        return [(a["name"], a["index"]) for a in appareils]
    except OSError:
        return []
    finally:
        audio.terminate()


class Enregistreur:
    """Enregistre le son du PC et le micro, en parallèle.

    Sans précision, ce sont les périphériques par défaut de Windows. `choix` permet
    d'en imposer un autre : {"pc": index, "micro": index}.
    """

    def __init__(self, chemin_pc, chemin_micro, choix=None):
        import numpy  # noqa: F401  chargé avant le départ, pas pendant la capture
        import pyaudiowpatch as pyaudio

        try:
            self.audio = pyaudio.PyAudio()
        except OSError as e:
            raise ErreurCapture(f"Le son de Windows ne répond pas. Détail : {e}") from e
        self.choix = choix or {}
        self.pistes = []
        self.debut = None
        self.duree = 0.0
        try:
            self._ouvrir("son du PC", "pc", chemin_pc)
            self._ouvrir("micro", "micro", chemin_micro, CLAQUEMENT)
        except ErreurCapture:
            self._liberer()
            raise

    def _trouver(self, role):
        if role in self.choix:
            return self.audio.get_device_info_by_index(self.choix[role])
        return appareil_par_defaut(self.audio, role)

    def _ouvrir(self, nom, role, chemin, muet=0.0):
        try:
            appareil = self._trouver(role)
            self.pistes.append(Piste(self.audio, nom, appareil, chemin, muet))
        except (OSError, LookupError, ValueError) as e:
            raise ErreurCapture(f"Impossible d'ouvrir : {nom}. Détail : {e}", role) from e

    def demarrer(self):
        self.debut = time.perf_counter()
        for role, piste in zip(("pc", "micro"), self.pistes):
            try:
                piste.demarrer(self.debut)
            except OSError as e:
                self._liberer()
                raise ErreurCapture(
                    f"Impossible de démarrer : {piste.nom}. Détail : {e}", role
                ) from e

    def secondes(self):
        return time.perf_counter() - self.debut

    def probleme(self):
        """Décrit un problème survenu pendant l'enregistrement, ou renvoie None."""
        for piste in self.pistes:
            if piste.erreur:
                return f"Écriture impossible ({piste.nom}) : {piste.erreur}"
            if not piste.flux.is_active():
                return f"Le périphérique s'est arrêté ({piste.nom} : {piste.appareil})."
        return None

    def arreter(self):
        """Arrête la capture et renvoie la durée en secondes."""
        self.duree = self.secondes()
        self._liberer(self.duree)
        return self.duree

    def _liberer(self, duree=0):
        erreur = None
        for piste in self.pistes:
            try:
                piste.arreter(duree)
            except ErreurCapture as e:
                erreur = e
        self.audio.terminate()
        if erreur:
            raise erreur
