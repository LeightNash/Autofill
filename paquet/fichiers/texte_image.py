"""SnipText : lit le texte d'une image avec le lecteur intégré à Windows, sans Internet."""

import re
import threading
from collections import Counter
from difflib import SequenceMatcher

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QImage

LANGUE = "fr-FR"  # lit aussi l'anglais, et garde les accents
# L'image est lue à plusieurs tailles, puis les lectures votent sur chaque mot.
AGRANDISSEMENTS = (2, 2.5, 3, 1.5)
RENFORTS = (4, 1)  # lectures en plus si un mot reste douteux, comme « atJCUne »

PUCE = re.compile(r"(\d{1,3}|[a-zA-Z])[.)]|[•◦▪●○·–—*-]")
MOTS_FRANCAIS = set(
    "à au aux avec ce ces cette dans de des du elle en est et il ils je la le les leur lu"
    " mais mes moi mon ne nous ou où par pas pour puis que qui sa sans ses si son sont sur"
    " ta te tes toi ton tu un une vos votre vous été être".split()
)
MOTS_ANGLAIS = set(
    "a an and are as at be but by can for from has have he his if in is it me my not of on"
    " or our she that the their they this to was we were will with you your".split()
)


class ErreurTexte(OSError):
    """Le texte n'a pas pu être lu."""


def lire_texte(image):
    """Texte de l'image, une ligne par ligne lue. Vide s'il n'y en a pas.

    À appeler hors du fil de l'interface : la lecture attend la réponse de Windows.
    """
    try:
        from winrt.windows.globalization import Language
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter
    except ImportError as e:
        raise ErreurTexte(f"Il manque une bibliothèque. Détail : {e}") from e

    lecteur = OcrEngine.try_create_from_language(Language(LANGUE))
    if lecteur is None:  # français absent de Windows : on prend la langue du PC
        lecteur = OcrEngine.try_create_from_user_profile_languages()
    if lecteur is None:
        raise ErreurTexte("Windows n'a aucune langue installée pour lire le texte.")

    cote = max(image.width(), image.height())
    limite = OcrEngine.max_image_dimension / cote

    def lire(facteur):
        agrandie = image.scaled(
            max(int(image.width() * facteur), 1),
            max(int(image.height() * facteur), 1),
            Qt.IgnoreAspectRatio,
            Qt.SmoothTransformation,
        ).convertToFormat(QImage.Format_RGB32)
        donnees = DataWriter()
        donnees.write_bytes(bytes(agrandie.constBits()))
        bitmap = SoftwareBitmap.create_copy_from_buffer(
            donnees.detach_buffer(),
            BitmapPixelFormat.BGRA8,
            agrandie.width(),
            agrandie.height(),
        )
        resultat = lecteur.recognize_async(bitmap).get()
        return _rattacher_puces([_ligne(li) for li in resultat.lines])

    facteurs = list(dict.fromkeys(min(a, limite) for a in AGRANDISSEMENTS))
    lectures = [lire(f) for f in facteurs]
    texte = _departager(lectures)
    # « SnipText » lu pareil partout est un vrai mot : pas besoin de renfort.
    if _casse_bizarre(m for m in texte.split() if any(m not in x.split() for x in lectures)):
        lectures += [lire(f) for f in RENFORTS if f <= limite and f not in facteurs]
        texte = _departager(lectures)
    lignes = texte.splitlines()
    return "\n".join(_typographie(ligne) for ligne in lignes).strip()


def _ligne(ligne):
    """Texte d'une ligne lue et sa place : (texte, gauche, haut, droite, bas)."""
    cadres = [mot.bounding_rect for mot in ligne.words]
    return (
        ligne.text,
        min(c.x for c in cadres),
        min(c.y for c in cadres),
        max(c.x + c.width for c in cadres),
        max(c.y + c.height for c in cadres),
    )


def _rattacher_puces(lignes):
    """Remet « 1. » ou « • » devant sa ligne : Windows les lit comme une colonne à part."""
    puces = [li for li in lignes if PUCE.fullmatch(li[0])]
    textes = [li for li in lignes if not PUCE.fullmatch(li[0])]
    debuts, seules = {}, []
    for puce in puces:
        milieu = (puce[2] + puce[4]) / 2
        voisines = [
            (li[1] - puce[3], n)
            for n, li in enumerate(textes)
            if li[2] <= milieu <= li[4] and 0 <= li[1] - puce[3] <= 5 * (li[4] - li[2])
        ]
        if voisines and min(voisines)[1] not in debuts:
            debuts[min(voisines)[1]] = puce[0]
        else:
            seules.append(puce)
    resultat = [
        (li[2], f"{debuts[n]} {li[0]}" if n in debuts else li[0])
        for n, li in enumerate(textes)
    ]
    for puce in seules:  # aucune ligne à sa droite : on la garde à sa hauteur
        place = next((n for n, r in enumerate(resultat) if r[0] >= puce[2]), len(resultat))
        resultat.insert(place, (puce[2], puce[0]))
    return "\n".join(texte for _, texte in resultat)


def _departager(lectures):
    """Corrige la première lecture là où une autre version obtient plus de voix."""
    base, *autres = (re.findall(r"\n|[^\s]+", texte) for texte in lectures)
    voix = Counter()  # (début, fin, mots proposés à la place) -> nombre de lectures
    for autre in autres:
        blocs = SequenceMatcher(None, base, autre, autojunk=False).get_opcodes()
        voix.update(
            (a, b, tuple(autre[c:d])) for op, a, b, c, d in blocs if op != "equal"
        )
    retenus = []
    for (debut, fin, mots), pour in voix.most_common():
        contre = len(lectures) - sum(
            n for (a, b, _), n in voix.items() if _se_touchent(a, b, debut, fin)
        )
        # À égalité, un mot comme « atJCUne » perd contre un mot normal.
        douteux = _casse_bizarre(base[debut:fin]) and not _casse_bizarre(mots)
        if (pour > contre or (douteux and pour >= contre)) and not any(
            _se_touchent(a, b, debut, fin) for a, b, _ in retenus
        ):
            if pour >= 2 or douteux:
                retenus.append((debut, fin, mots))
    for debut, fin, mots in sorted(retenus, reverse=True):
        base[debut:fin] = mots
    return re.sub(r" ?\n ?", "\n", " ".join(base))


def _se_touchent(a, b, debut, fin):
    """Vrai si deux morceaux de la lecture se recouvrent, ou sont au même endroit."""
    return (a, b) == (debut, fin) or (a < fin and debut < b)


def _casse_bizarre(mots):
    return any(re.search(r"[a-zà-ÿ][A-ZÀ-Þ]", mot) for mot in mots)


def _typographie(ligne):
    """Rétablit les espaces et le « n° » du français, souvent perdus à la lecture."""
    # Windows lit parfois « au » comme « atJ » : « atJtOUr », « atJCUne ».
    ligne = re.sub(r"\b([aA])tJ(\w*)", lambda m: f"{m[1]}u{m[2].lower()}", ligne)
    mots = re.findall(r"[^\W\d_]+", ligne.lower())
    francais = sum(m in MOTS_FRANCAIS for m in mots)
    if francais <= sum(m in MOTS_ANGLAIS for m in mots):
        return ligne  # anglais, code ou doute : on ne touche à rien
    ligne = re.sub(r"«\s*", "« ", ligne)
    ligne = re.sub(r"\s*»", " »", ligne)
    ligne = re.sub(r"(?<=[\w»)€%])([:;?!]+)(?=\s|$)", r" \1", ligne)
    ligne = re.sub(r"\s+,(?=\s|$)", ",", ligne)
    ligne = re.sub(r"^A (?=(savoir|partir|propos|noter|faire|bientôt|côté|la|le)\b)", "À ", ligne)
    ligne = re.sub(r"(?<=\d,\d\d) C\b", " €", ligne)  # « 12,50 € » lu « 12,50 C »
    return re.sub(r"\b([Nn])o (?=\d)", r"\1° ", ligne)


class LectureTexte(QObject):
    """Lit une image en arrière-plan, pour ne pas figer la fenêtre."""

    lu = Signal(str)
    echec = Signal(str)

    def demarrer(self, image):
        threading.Thread(target=self._lire, args=(image,), daemon=True).start()

    def _lire(self, image):
        try:
            texte = lire_texte(image)
        except Exception as e:
            self.echec.emit(str(e))
        else:
            self.lu.emit(texte)
