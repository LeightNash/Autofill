# Autofill : instructions pour l'IA

Tu aides la personne qui utilise ce dossier à corriger ou faire évoluer Autofill sur son PC. Elle n'est probablement pas développeuse.

## Comment travailler avec elle

- Réponds dans sa langue, simplement, sans jargon.
- Avant de coder, explique en quelques lignes ce que tu vas changer et attends son accord.
- Avance par petites étapes. Après chacune, dis-lui quoi tester et à quoi s'attendre.
- Si la demande est floue, propose des réponses au choix.

## Avant chaque modification

1. Vérifie qu'Autofill est fermé.
2. Fais une sauvegarde :
   `powershell -ExecutionPolicy Bypass -File installation\sauvegarde.ps1 -Nom avant_<sujet>`
3. Après la modification, lance les deux vérifications ci-dessous.

Pour revenir en arrière : `Restaurer.bat`, ou `installation\sauvegarde.ps1 -Restaurer -Nom <nom du dossier dans sauvegardes>`. La sauvegarde `..._origine` est la version installée au départ. Une restauration remet les fichiers sauvegardés, mais ne supprime pas les fichiers ajoutés depuis.

## Lancer et vérifier

```powershell
.venv\Scripts\python.exe app.py                               # ouvre l'app, erreurs visibles ici
.venv\Scripts\python.exe -m unittest discover tests -v        # tests automatiques
.venv\Scripts\python.exe installation\verifier.py test        # FFmpeg, son, transcription, voix
```

Ces deux vérifications n'enregistrent ni le micro ni l'écran. Elles ne remplacent pas un vrai essai : demande à la personne d'enregistrer 10 secondes, de transcrire et d'écouter le résultat.

## Quel fichier fait quoi

| Fichier | Rôle |
| --- | --- |
| `app.py` | Fenêtre principale, enchaînement enregistrer, créer le fichier, transcrire |
| `capture_audio.py` | Enregistre le son du PC (WASAPI loopback) et le micro, synchronisés |
| `ecran.py` | Filme l'écran avec FFmpeg : `ddagrab` + NVENC, sinon `gdigrab` + x264 |
| `montage.py` | Crée le MP3 ou le MP4, trouve FFmpeg |
| `transcription.py` | Transcription faster-whisper, fusion des pistes, fichier texte |
| `fenetre_fichier.py` | Écran « Transcrire un fichier », affiché dans la fenêtre principale : choisir ou déposer un MP3, un MP4... |
| `voix.py` | Qui parle quand (pyannote), dans un programme séparé |
| `capture_ecran.py`, `selection_zone.py`, `apercu.py` | Captures d'écran, zone, retouches |
| `texte_image.py` | « Copier le texte d'une zone » : lit le texte avec l'outil intégré à Windows |
| `reglages.py`, `fenetre_reglages.py` | Réglages (`reglages.ini`) et leur écran, affiché dans la fenêtre principale |
| `langue.py` | Traductions français vers anglais |
| `theme_cyber.py`, `polices\`, `images\` | « Thème 2 » (`webcore`). Le « Thème 1 » (`moderne`, par défaut) est dans `app.STYLE`. Un thème de plus s'ajoute dans `reglages.THEMES` |
| `composants.py` | Interrupteur, choix collé, ligne « nom et champ », icônes dessinées, place réservée des messages |
| `installation\` | Installateur, vérification, sauvegarde, désinstallation |

## Options

À l'installation, la personne coche ce qu'elle veut : transcription, accélération NVIDIA, séparation des voix. `installation\options.ps1` décrit les options, leur poids et leurs dépendances. Chaque option a son fichier `requirements-*.txt`. Le bouton « Ajouter une option » des réglages ferme Autofill, lance `Ajouter_des_options.bat -Relancer`, puis l'installateur rouvre Autofill.

Le code doit donc marcher quand une option manque : `faster_whisper`, `nvidia`, `torch` et `pyannote` ne s'importent qu'au moment de servir, jamais en haut de `app.py`. Voir `app.transcription_installee` et `transcription.acceleration_installee`.

Créés sur ce PC : `.venv` (bibliothèques), `ffmpeg`, `modeles`, `Enregistrements`, `sauvegardes`, `reglages.ini`, `journal.txt` (erreurs de l'app), `installation.log`.

## Règles à ne pas casser

- Tout reste en local. Aucun son, texte, image ou statistique ne part sur Internet. Seuls les téléchargements d'installation sont permis.
- Deux pistes séparées et synchronisées : son du PC et micro. La piste micro est toujours « Moi ».
- La transcription ne démarre que si la personne l'a demandée ou réglée sur « Toujours ».
- En cas d'erreur, les pistes WAV restent dans le dossier. Ne supprime jamais un enregistrement.
- Sans carte NVIDIA, tout doit continuer à marcher sur le processeur, avec un message clair.
- Un jeton Hugging Face ne s'écrit jamais dans un fichier, un journal ou le code.
- `voix.py` fait ses calculs dans un programme séparé : les bibliothèques NVIDIA de pyannote (CUDA 13) et de faster-whisper (CUDA 12) se gêneraient.
- « Transcrire un fichier » lit l'original sans jamais le modifier, et n'écrase aucun texte existant.
- Les travaux longs passent par `Tache` (un fil séparé), sinon la fenêtre se fige.
- Tout texte affiché passe par `poser` ou `tr`, avec sa traduction dans `langue.ANGLAIS`.
- Les chemins peuvent contenir des espaces, des accents ou un `#`. Garde la forme `file:` dans `montage._ligne_concat`.
- Les textes des scripts de `installation\` existent en français et en anglais, avec `T 'français' 'anglais'` (`_t` en Python).

## Licence

Le code d'Autofill est sous licence MIT (`LICENSE.txt`). Garde ce fichier si le code est partagé. Les briques externes ont leur propre licence, voir `LICENCES.md`.

## Bibliothèques

Les versions de `versions.txt` ont été testées ensemble. Ne mets rien à jour sans raison : par exemple, `av` 19 casse faster-whisper 1.2.1. Pour en ajouter une, note sa version exacte dans `requirements.txt` (ou le fichier de l'option concernée), puis :

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt -c versions.txt
```

## Problèmes fréquents

- **Rien ne s'ouvre** : lis la fin de `journal.txt`, puis lance `app.py` avec `python.exe` comme ci-dessus.
- **Pas de question sur la transcription** : l'option n'est pas installée. Propose Réglages, « Ajouter une option ».
- **Transcription lente** : `verifier.py test` dit si la carte graphique sert. Sinon, propose de mettre à jour le pilote NVIDIA.
- **Installation abîmée** : relancer `INSTALLER.bat` du paquet et répondre Non à « Remplacer le code ? » répare sans perdre le code modifié.
- **Dossier déplacé** : `.venv` et les raccourcis contiennent l'ancien chemin. Remets le dossier à sa place.
