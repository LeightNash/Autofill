# Autofill

Boîte à outils Windows : enregistrer le son ou l'écran, transcrire, faire des captures, copier le texte d'une image. Tout reste sur ton PC.

## Le modifier avec ton IA

C'est le but d'Autofill. Ouvre ce dossier avec une IA comme Claude et dis ce que tu veux changer. `CLAUDE.md` lui explique comment faire. `Sauvegarder.bat` garde une copie du code, `Restaurer.bat` revient en arrière.

## À savoir

- Ne déplace pas ce dossier : Autofill ne se lancerait plus.
- Autofill enregistre le casque et le micro **par défaut** de Windows. Règle tes autres logiciels dessus.
- Les enregistrements vont dans `Enregistrements` (modifiable dans les réglages, bouton en haut à droite). Une transcription de fichier est enregistrée à côté du fichier.
- Préviens les personnes que tu enregistres.
- Ajouter une option (transcription, NVIDIA, séparer les voix) : réglages, « Ajouter une option ». Séparer les voix demande un jeton Hugging Face gratuit, tout est expliqué.
- Un problème : lis le message orange, puis `journal.txt`. Après une erreur, les pistes `micro.wav` et `son_du_pc.wav` restent dans le dossier de l'enregistrement.
- Réparer : relance `INSTALLER.bat`. Désinstaller : `Desinstaller.bat` (tes enregistrements sont gardés).


///


# Autofill

Windows toolkit: record sound or screen, transcribe, take screenshots, copy text from an image. Everything stays on your PC.

## Change it with your AI

That is the point of Autofill. Open this folder with an AI such as Claude and say what you want to change. `CLAUDE.md` tells it how. `Sauvegarder.bat` saves a copy of the code, `Restaurer.bat` goes back.

## Good to know

- Do not move this folder: Autofill would no longer start.
- Autofill records the Windows **default** headset and microphone. Set your other software to use them.
- Recordings go to `Enregistrements` (changeable in settings, top right button). A file transcript is saved next to the file.
- Tell people when you record them.
- Add an option (transcription, NVIDIA, tell voices apart): settings, "Add an option". Telling voices apart needs a free Hugging Face token, everything is explained.
- A problem: read the orange message, then `journal.txt`. After an error, the `micro.wav` and `son_du_pc.wav` tracks stay in the recording folder.
- Repair: run `INSTALLER.bat` again. Uninstall: `Desinstaller.bat` (your recordings are kept).
