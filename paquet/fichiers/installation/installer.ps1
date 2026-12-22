# Installateur d'Autofill. Lancé par INSTALLER.bat, ou par Ajouter_des_options.bat.
# Tout va dans un seul dossier (par défaut C:\Users\<toi>\Autofill), sauf Python et,
# s'il manque, le composant Visual C++ de Microsoft.
param(
    [string]$Dossier = '',    # par défaut : C:\Users\<toi>\Autofill
    # Sans la fenêtre de choix : 'base', ou une liste comme 'transcription,nvidia'.
    [string]$Options = '',
    [ValidateSet('demander', 'fr', 'en')][string]$Langue = 'demander',
    [switch]$SansRaccourcis,
    [switch]$Relancer,        # rouvre Autofill à la fin (bouton « Ajouter une option » des réglages)
    [switch]$SansQuestion     # prend la réponse par défaut partout (pour les tests)
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$PYTHON_URL = 'https://www.python.org/ftp/python/3.13.17/python-3.13.17-amd64.exe'
$PYTHON_SHA = '5da012101ba2e17113a9a1cd901e9ce1441086f2b7ecb5de06ec94163899a190'
$FFMPEG_URL = 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip'
$FFMPEG_SHA = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
$VC_URL = 'https://aka.ms/vs/17/release/vc_redist.x64.exe'

$Source = Split-Path $PSScriptRoot -Parent
# Lancé depuis une copie déjà installée : on travaille sur elle, pas sur une autre.
$SurPlace = Test-Path -LiteralPath (Join-Path $Source '.venv')
if ($SurPlace) { $Dossier = $Source }
if (-not $Dossier) { $Dossier = Join-Path $env:USERPROFILE 'Autofill' }
$Dossier = [IO.Path]::GetFullPath($Dossier).TrimEnd('\')
$Cache = Join-Path $Dossier '.cache_installation'
$Py = Join-Path $Dossier '.venv\Scripts\python.exe'

# --- Langue ---

. (Join-Path $PSScriptRoot 'langue.ps1')
if ($Langue -eq 'demander') {
    $Langue = Get-LangueAutofill $Dossier
    if (-not $SurPlace -and -not $SansQuestion) {
        do {
            Write-Host ''
            $r = (Read-Host '  1 = Français, 2 = English').Trim()
        } while ($r -notin '1', '2')
        $Langue = if ($r -eq '2') { 'en' } else { 'fr' }
    }
}
Set-LangueAutofill $Langue
. (Join-Path $PSScriptRoot 'options.ps1')

# --- Affichage et questions ---

function Write-Etape($texte) {
    Write-Host ''
    Write-Host "=== $texte ===" -ForegroundColor Cyan
}
function Write-Bon($texte) { Write-Host "  [OK] $texte" -ForegroundColor Green }
function Write-Attention($texte) { Write-Host "  [!]  $texte" -ForegroundColor Yellow }

function Read-OuiNon($question, [bool]$defaut) {
    if ($SansQuestion) { return $defaut }
    $choix = if ($defaut) { T 'O/n' 'Y/n' } else { T 'o/N' 'y/N' }
    while ($true) {
        $r = (Read-Host "$question [$choix]").Trim().ToLower()
        if ($r -eq '') { return $defaut }
        if ($r -in 'o', 'oui', 'y', 'yes') { return $true }
        if ($r -in 'n', 'non', 'no') { return $false }
        Write-Host (T '  Tape O pour oui ou N pour non, puis Entrée.' '  Type Y for yes or N for no, then Enter.')
    }
}
function Wait-Entree($texte) {
    if (-not $SansQuestion) { [void](Read-Host "$texte") }
}

# --- Outils ---

function Get-Fichier($url, $sortie, $sha) {
    <# Télécharge, reprend si la connexion coupe, et vérifie l'empreinte du fichier. #>
    if ($sha -and (Test-Path -LiteralPath $sortie)) {
        if ((Get-FileHash -LiteralPath $sortie -Algorithm SHA256).Hash -eq $sha) { return }
        Remove-Item -LiteralPath $sortie -Force
    }
    & "$env:SystemRoot\System32\curl.exe" -L --fail --retry 5 --retry-delay 3 --progress-bar -o $sortie $url
    if ($LASTEXITCODE) { throw (T "Le téléchargement a échoué : $url. Vérifie ta connexion Internet." "The download failed: $url. Check your Internet connection.") }
    if ($sha -and (Get-FileHash -LiteralPath $sortie -Algorithm SHA256).Hash -ne $sha) {
        Remove-Item -LiteralPath $sortie -Force
        throw (T "Le fichier téléchargé n'est pas celui attendu, je l'ai supprimé : $url" "The downloaded file is not the expected one, so I deleted it: $url")
    }
}

function Assert-Signature($fichier, $editeur) {
    $s = Get-AuthenticodeSignature -LiteralPath $fichier
    if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notlike "*O=$editeur*") {
        Remove-Item -LiteralPath $fichier -Force
        throw (T "La signature de $editeur est absente ou incorrecte, j'ai supprimé le fichier." "The signature from $editeur is missing or wrong, so I deleted the file.")
    }
}

function Find-Python {
    foreach ($racine in 'HKCU:\SOFTWARE\Python\PythonCore\3.13\InstallPath',
                        'HKLM:\SOFTWARE\Python\PythonCore\3.13\InstallPath') {
        $cle = Get-ItemProperty -Path $racine -ErrorAction SilentlyContinue
        if ($cle -and $cle.ExecutablePath -and (Test-Path -LiteralPath $cle.ExecutablePath)) {
            return $cle.ExecutablePath
        }
    }
}

function Get-CarteNvidia {
    $smi = Join-Path $env:SystemRoot 'System32\nvidia-smi.exe'
    if (-not (Test-Path $smi)) { return $null }
    try { $r = & $smi --query-gpu=name,driver_version --format=csv,noheader } catch { return $null }
    if ($LASTEXITCODE -or -not $r) { return $null }
    return @($r)[0]
}

function Invoke-Pip {
    & $Py -m pip install --disable-pip-version-check --no-input --cache-dir $Cache `
        --retries 10 --timeout 60 --log (Join-Path $Dossier 'installation_pip.log') `
        -c (Join-Path $Dossier 'versions.txt') @args
    if ($LASTEXITCODE) {
        throw (T "L'installation des bibliothèques a échoué. Relance l'installateur : il reprendra les fichiers déjà téléchargés." "Installing the libraries failed. Run the installer again: it will reuse what is already downloaded.")
    }
}

function Invoke-Verifier($action) {
    & $Py (Join-Path $Dossier 'installation\verifier.py') $action | Out-Host
    return $LASTEXITCODE
}

function New-Raccourci($repertoire) {
    $shell = New-Object -ComObject WScript.Shell
    $cible = Join-Path $Dossier '.venv\Scripts\pythonw.exe'
    foreach ($nom in 'Autofill', 'Autofill (2)', 'Autofill (3)') {
        $chemin = Join-Path $repertoire "$nom.lnk"
        # Ne remplace jamais le raccourci d'une autre copie d'Autofill.
        if ((Test-Path -LiteralPath $chemin) -and
            $shell.CreateShortcut($chemin).TargetPath -ne $cible) { continue }
        $lien = $shell.CreateShortcut($chemin)
        $lien.TargetPath = $cible
        $lien.Arguments = 'app.py'
        $lien.WorkingDirectory = $Dossier
        $lien.IconLocation = Join-Path $Dossier 'autofill.ico'
        $lien.Description = 'Autofill'
        $lien.Save()
        return $chemin
    }
    throw (T 'Plusieurs raccourcis Autofill existent déjà ici.' 'Several Autofill shortcuts already exist here.')
}

# --- Étapes ---

function Step-VerifierPC {
    Write-Etape (T '1/8  Vérification du PC' '1/8  Checking this PC')
    if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
        throw (T 'Autofill demande un Windows 64 bits sur processeur Intel ou AMD.' 'Autofill needs 64-bit Windows on an Intel or AMD processor.')
    }
    if ([Environment]::OSVersion.Version.Build -lt 17763) {
        throw (T 'Autofill demande Windows 10 (version 1809 ou plus récente) ou Windows 11.' 'Autofill needs Windows 10 (version 1809 or later) or Windows 11.')
    }
    Write-Bon (T 'Windows est compatible.' 'Windows is compatible.')
    $ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
    if ($ram -lt 8) { Write-Attention (T "Mémoire : $ram Go. 8 Go ou plus sont conseillés." "Memory: $ram GB. 8 GB or more is recommended.") }
    else { Write-Bon (T "Mémoire : $ram Go." "Memory: $ram GB.") }

    $carte = Get-CarteNvidia
    if ($carte) { Write-Bon (T "Carte NVIDIA : $carte (nom, version du pilote)." "NVIDIA card: $carte (name, driver version).") }
    else { Write-Attention (T 'Pas de carte NVIDIA utilisable : la transcription sera plus lente.' 'No usable NVIDIA card: transcription will be slower.') }
    $script:Carte = [bool]$carte

    $racine = [IO.Path]::GetPathRoot($Dossier)
    $script:Libre = (New-Object IO.DriveInfo $racine).AvailableFreeSpace / 1GB
    Write-Bon ((T "Place libre sur {0} : {1:N0} Go." "Free space on {0}: {1:N0} GB.") -f $racine, $script:Libre)
}

function Step-Choisir {
    Write-Etape (T '2/8  Choix des options' '2/8  Choosing the options')
    $installees = @(Get-OptionsInstallees $Dossier)
    $base = Test-Path -LiteralPath (Join-Path $Dossier 'ffmpeg\ffprobe.exe')
    if ($Options) {
        $choix = @($Options -split '[,\s]+' | Where-Object { $_ -and $_ -ne 'base' })
        $inconnues = @($choix | Where-Object { $_ -notin $OptionsAutofill.Code })
        if ($inconnues) { throw (T "Option inconnue : $inconnues" "Unknown option: $inconnues") }
    } else {
        $choix = if ($base) { $installees } else { @('transcription') + @(if ($script:Carte) { 'nvidia' }) }
        if (-not $SansQuestion) {
            Write-Host (T "  Une fenêtre s'ouvre : coche ce que tu veux, puis clique sur Installer." '  A window opens: tick what you want, then click Install.')
            $choix = Read-Options $Dossier $installees $choix $base $script:Libre $script:Carte
            if ($null -eq $choix) { return $false }
        }
    }
    # Ce qui est déjà là est gardé, et vérifié en passant.
    $script:Choix = @(Complete-Options (@($choix) + $installees))
    $poids = Get-PoidsAjoute $script:Choix $installees $base
    $besoin = Get-PlaceNecessaire $poids
    if ($script:Libre -lt $besoin) {
        throw (T "Il reste $(Format-Go $script:Libre) et il faut $(Format-Go $besoin). Libère de la place ou choisis moins d'options." "There is $(Format-Go $script:Libre) left and $(Format-Go $besoin) is needed. Free some space or choose fewer options.")
    }
    foreach ($o in $OptionsAutofill | Where-Object Code -in $script:Choix) { Write-Bon $o.Nom }
    Write-Bon (T "À installer : $(Format-Go $poids)." "To install: $(Format-Go $poids).")
    return $true
}

function Copy-Manquants {
    <# Réparation : remet les fichiers absents sans toucher aux autres. #>
    foreach ($f in Get-ChildItem -LiteralPath $Source -Recurse -File) {
        $relatif = $f.FullName.Substring($Source.Length + 1)
        $cible = Join-Path $Dossier $relatif
        if (Test-Path -LiteralPath $cible) { continue }
        New-Item -ItemType Directory -Force (Split-Path $cible -Parent) | Out-Null
        Copy-Item -LiteralPath $f.FullName -Destination $cible
        Unblock-File -LiteralPath $cible
        Write-Bon (T "Fichier remis : $relatif" "File put back: $relatif")
    }
}

function Step-CopierFichiers {
    Write-Etape (T "3/8  Copie d'Autofill" "3/8  Copying Autofill")
    if ($Source -eq $Dossier) { Write-Bon (T 'Les fichiers sont déjà en place.' 'The files are already in place.'); return }
    if (Test-Path -LiteralPath (Join-Path $Dossier 'app.py')) {
        Write-Attention (T "Autofill est déjà installé dans $Dossier." "Autofill is already installed in $Dossier.")
        Write-Host (T '       Non = réparer en gardant ton code actuel, même modifié avec une IA.' '       No  = repair and keep your current code, even if you changed it with an AI.')
        Write-Host (T "       Oui = remettre le code d'origine de ce paquet (je sauvegarde le tien avant)." "       Yes = go back to the original code of this package (yours is backed up first).")
        if (-not (Read-OuiNon (T '  Remplacer le code ?' '  Replace the code?') $false)) { Write-Bon (T 'Ton code est conservé.' 'Your code is kept.'); Copy-Manquants; return }
        & (Join-Path $PSScriptRoot 'sauvegarde.ps1') -Dossier $Dossier -Nom 'avant_installation'
    } elseif ((Test-Path -LiteralPath $Dossier) -and
              (Get-ChildItem -LiteralPath $Dossier -Force | Where-Object Name -ne 'installation.log')) {
        throw (T "Le dossier $Dossier existe déjà et contient autre chose. Renomme-le, puis relance." "The folder $Dossier already exists and holds something else. Rename it, then run this again.")
    }
    New-Item -ItemType Directory -Force $Dossier | Out-Null
    Get-ChildItem -LiteralPath $Source -Force |
        Copy-Item -Destination $Dossier -Recurse -Force
    # Retire la marque « vient d'Internet », sinon Windows avertit à chaque lancement.
    Get-ChildItem -LiteralPath $Dossier -Recurse -File | Unblock-File
    # Première installation : Autofill s'ouvre dans la langue choisie ici.
    $ini = Join-Path $Dossier 'reglages.ini'
    if (-not (Test-Path -LiteralPath $ini)) { [IO.File]::WriteAllText($ini, "[General]`r`nlangue=$Langue`r`n") }
    & (Join-Path $Dossier 'installation\sauvegarde.ps1') -Dossier $Dossier -Nom 'origine'
    Write-Bon (T "Autofill est dans $Dossier." "Autofill is in $Dossier.")
}

function Step-Python {
    Write-Etape (T '4/8  Python et composants' '4/8  Python and components')
    New-Item -ItemType Directory -Force $Cache | Out-Null
    $python = Find-Python
    if (-not $python) {
        Write-Host (T '  Téléchargement de Python 3.13 depuis python.org...' '  Downloading Python 3.13 from python.org...')
        $f = Join-Path $Cache 'python.exe'
        Get-Fichier $PYTHON_URL $f $PYTHON_SHA
        Assert-Signature $f 'Python Software Foundation'
        Write-Host (T '  Installation de Python...' '  Installing Python...')
        $p = Start-Process $f -Wait -PassThru -ArgumentList '/quiet InstallAllUsers=0 PrependPath=0 Include_test=0 Include_launcher=0 Shortcuts=0'
        $python = Find-Python
        if (-not $python) { throw (T "Python ne s'est pas installé (code $($p.ExitCode))." "Python was not installed (code $($p.ExitCode)).") }
    }
    Write-Bon "Python : $python"

    $manque = 'msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll' |
        Where-Object { -not (Test-Path "$env:SystemRoot\System32\$_") }
    if ($manque) {
        Write-Host (T '  Il manque un composant officiel de Microsoft (Visual C++).' '  An official Microsoft component is missing (Visual C++).')
        Write-Host (T "  Windows va demander l'autorisation de l'installer : clique sur Oui." "  Windows will ask for permission to install it: click Yes.")
        $f = Join-Path $Cache 'vc_redist.exe'
        Get-Fichier $VC_URL $f $null
        Assert-Signature $f 'Microsoft Corporation'
        $p = Start-Process $f -Wait -PassThru -Verb RunAs -ArgumentList '/install /quiet /norestart'
        if ($p.ExitCode -notin 0, 1638, 3010) { throw (T "Le composant Visual C++ ne s'est pas installé (code $($p.ExitCode))." "The Visual C++ component was not installed (code $($p.ExitCode)).") }
    }
    Write-Bon (T 'Composant Visual C++ présent.' 'Visual C++ component found.')

    $utilisable = $false
    if (Test-Path -LiteralPath $Py) { & $Py -c 'import pip'; $utilisable = -not $LASTEXITCODE }
    if (-not $utilisable) {
        & $python -m venv --clear (Join-Path $Dossier '.venv')
        if ($LASTEXITCODE) { throw (T "L'espace Python d'Autofill n'a pas pu être créé." "The Python space for Autofill could not be created.") }
    }
    Write-Bon (T 'Autofill a son propre espace Python, séparé du reste du PC.' 'Autofill has its own Python space, separate from the rest of the PC.')
}

function Step-FFmpeg {
    Write-Etape (T '5/8  FFmpeg (création des MP3 et MP4)' '5/8  FFmpeg (creates the MP3 and MP4 files)')
    $cible = Join-Path $Dossier 'ffmpeg'
    if (-not (Test-Path -LiteralPath (Join-Path $cible 'ffprobe.exe'))) {
        $zip = Join-Path $Cache 'ffmpeg.zip'
        $extrait = Join-Path $Cache 'ffmpeg'
        Get-Fichier $FFMPEG_URL $zip $FFMPEG_SHA
        Expand-Archive -LiteralPath $zip -DestinationPath $extrait -Force
        New-Item -ItemType Directory -Force $cible | Out-Null
        foreach ($nom in 'LICENSE', 'ffmpeg.exe', 'ffprobe.exe') {
            Get-ChildItem -LiteralPath $extrait -Recurse -File -Filter $nom |
                Select-Object -First 1 | Copy-Item -Destination $cible
        }
    }
    Write-Bon (T 'FFmpeg est prêt.' 'FFmpeg is ready.')
}

function Step-Bibliotheques {
    Write-Etape (T '6/8  Bibliothèques' '6/8  Libraries')
    Write-Host (T "  C'est l'étape la plus longue. Laisse cette fenêtre ouverte, beaucoup de texte défile." "  This is the longest step. Keep this window open, a lot of text scrolls by.")
    $listes = @('-r', (Join-Path $Dossier 'requirements.txt'))
    if ('transcription' -in $script:Choix) { $listes += '-r', (Join-Path $Dossier 'requirements-transcription.txt') }
    if ('nvidia' -in $script:Choix) { $listes += '-r', (Join-Path $Dossier 'requirements-nvidia.txt') }
    if ('voix' -in $script:Choix) {
        $type = if ('voix-nvidia' -in $script:Choix) { 'nvidia' } else { 'processeur' }
        $listes += '-r', (Join-Path $Dossier "requirements-voix-$type.txt")
    }
    Invoke-Pip @listes
    Write-Bon (T 'Bibliothèques installées.' 'Libraries installed.')
    if ('transcription' -notin $script:Choix) { return }
    Write-Host (T '  Modèle de transcription (1,6 Go)...' '  Transcription model (1.6 GB)...')
    if (Invoke-Verifier 'modele') { throw (T "Le modèle de transcription n'a pas pu être téléchargé. Relance l'installateur pour reprendre." "The transcription model could not be downloaded. Run the installer again to resume.") }
    Write-Bon (T 'Modèle de transcription installé.' 'Transcription model installed.')
}

function Step-Voix {
    Write-Etape (T '7/8  Séparation des voix' '7/8  Telling voices apart')
    if ('voix' -notin $script:Choix) { Write-Bon (T 'Option non choisie.' 'Option not chosen.'); return }
    if (Test-Path -LiteralPath (Join-Path $Dossier 'modeles\voix\complet')) {
        Write-Bon (T 'Le modèle des voix est déjà là.' 'The voice model is already here.')
        return
    }
    $depot = 'https://huggingface.co/pyannote/speaker-diarization-community-1'
    Write-Host ''
    Write-Host (T '  Pourquoi un compte ? Les auteurs du modèle demandent que chacun accepte' '  Why an account? The authors of the model ask everyone to accept')
    Write-Host (T "  leurs conditions. C'est gratuit. Ensuite, tout se passe sur ton PC." "  their terms. It is free. After that, everything happens on your PC.")
    Write-Host ''
    Write-Host (T '  A. Crée un compte, ou connecte-toi : https://huggingface.co/join' '  A. Create an account, or sign in: https://huggingface.co/join')
    Wait-Entree (T "     Entrée pour ouvrir la page" "     Press Enter to open the page")
    if (-not $SansQuestion) { Start-Process 'https://huggingface.co/join' }
    Write-Host (T "  B. Accepte les conditions du modèle (formulaire en haut de la page) :" "  B. Accept the terms of the model (form at the top of the page):")
    Write-Host "     $depot"
    Wait-Entree (T "     Quand ton compte est prêt, Entrée pour ouvrir la page" "     When your account is ready, press Enter to open the page")
    if (-not $SansQuestion) { Start-Process $depot }
    Write-Host (T '  C. Crée un jeton : bouton « Create new token », type « Read », puis copie-le.' '  C. Create a token: "Create new token" button, type "Read", then copy it.')
    Write-Host '     https://huggingface.co/settings/tokens'
    Wait-Entree (T "     Quand les conditions sont acceptées, Entrée pour ouvrir la page" "     When the terms are accepted, press Enter to open the page")
    if (-not $SansQuestion) { Start-Process 'https://huggingface.co/settings/tokens' }
    Write-Host (T "  D. Colle le jeton (il commence par hf_) dans la petite fenêtre qui s'ouvre." "  D. Paste the token (it starts with hf_) in the small window that opens.")
    Write-Host (T "     Il sert une seule fois et n'est pas enregistré." "     It is used once and is not saved.")
    do {
        & $Py (Join-Path $Dossier 'voix.py') installer | Out-Host
        $reussi = -not $LASTEXITCODE
    } while (-not $reussi -and (Read-OuiNon (T '  Réessayer ?' '  Try again?') $false))
    if ($reussi) { Write-Bon (T 'Reconnaissance des voix installée. Tu peux supprimer le jeton sur Hugging Face.' 'Voice recognition installed. You can delete the token on Hugging Face.') }
    else { Write-Attention (T 'Pas installée. Le reste fonctionne. Pour réessayer : Ajouter_des_options.bat.' 'Not installed. The rest works. To try again: Ajouter_des_options.bat.') }
}

function Step-Finir {
    Write-Etape (T '8/8  Test et raccourcis' '8/8  Test and shortcuts')
    Write-Host (T "  Le test n'enregistre ni ton micro ni ton écran." "  The test does not record your microphone or your screen.")
    $echec = Invoke-Verifier 'test'
    if ($echec) { throw (T "Le test a trouvé un problème (lignes [ECHEC] ci-dessus)." "The test found a problem ([ECHEC] lines above).") }
    if (-not $SansRaccourcis -and -not $SurPlace) {
        $bureau = New-Raccourci ([Environment]::GetFolderPath('Desktop'))
        $menu = New-Raccourci ([Environment]::GetFolderPath('Programs'))
        Write-Bon (T "Raccourcis créés : Bureau et menu Démarrer ($([IO.Path]::GetFileNameWithoutExtension($bureau)))." "Shortcuts created: Desktop and Start menu ($([IO.Path]::GetFileNameWithoutExtension($bureau))).")
    }
    # Le cache ne sert qu'à reprendre une installation interrompue.
    Remove-Item -LiteralPath $Cache -Recurse -Force -ErrorAction SilentlyContinue
}

function Test-AutofillOuvert {
    [bool](Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
        Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith("$Dossier\.venv\", 'OrdinalIgnoreCase') })
}

function Open-Autofill {
    Start-Process (Join-Path $Dossier '.venv\Scripts\pythonw.exe') -ArgumentList 'app.py' -WorkingDirectory $Dossier
}

# --- Déroulement ---

# Les réglages Python du PC ne doivent pas se mêler à l'installation.
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONUTF8 = '1'
$env:PIP_CONFIG_FILE = 'nul'
Remove-Item Env:PYTHONPATH, Env:PYTHONHOME, Env:VIRTUAL_ENV -ErrorAction SilentlyContinue

$journal = $false
try {
    Write-Host ''
    Write-Host (T '  AUTOFILL : INSTALLATION' '  AUTOFILL: INSTALLATION') -ForegroundColor White
    Write-Host (T '  Boîte à outils que tu modifies avec ton IA. Rien n''est envoyé sur Internet.' '  A toolkit you change with your AI. Nothing is sent online.')
    # Lancé par Autofill, qui se ferme : on lui laisse le temps de finir.
    $limite = (Get-Date).AddSeconds($(if ($Relancer) { 20 } else { 0 }))
    while (($ouvert = Test-AutofillOuvert) -and (Get-Date) -lt $limite) { Start-Sleep -Milliseconds 500 }
    if ($ouvert) {
        throw (T "Autofill est ouvert. Ferme-le, puis relance l'installateur." "Autofill is open. Close it, then run the installer again.")
    }
    Step-VerifierPC
    if (-not (Step-Choisir)) { Write-Host (T '  Rien n''a été installé.' '  Nothing was installed.'); if ($Relancer) { Open-Autofill }; exit 0 }
    New-Item -ItemType Directory -Force $Dossier | Out-Null
    try { Start-Transcript -LiteralPath (Join-Path $Dossier 'installation.log') -Force | Out-Null; $journal = $true } catch { }
    Step-CopierFichiers
    Step-Python
    Step-FFmpeg
    Step-Bibliotheques
    Step-Voix
    Step-Finir
    Write-Host ''
    Write-Host (T "  C'EST PRÊT." "  READY.") -ForegroundColor Green
    if (-not $SurPlace) {
        Write-Host (T '  Lance Autofill avec son icône sur le Bureau.' '  Start Autofill with its icon on the Desktop.')
        Write-Host (T '  Pour ajouter une option plus tard : Réglages (rouage), « Ajouter une option ».' '  To add an option later: Settings (gear), "Add an option".')
        Write-Host (T '  Pour le faire évoluer : ouvre son dossier avec Claude et dis ce que tu veux.' '  To change it: open its folder with Claude and say what you want.')
        if (-not $SansQuestion -and (Read-OuiNon (T '  Ouvrir Autofill maintenant ?' '  Open Autofill now?') $true)) { Open-Autofill }
    } elseif ($Relancer) {
        Write-Host (T '  Autofill se rouvre.' '  Autofill is opening again.')
        Open-Autofill
    }
    $code = 0
} catch {
    Write-Host ''
    Write-Host (T "  L'INSTALLATION S'EST ARRÊTÉE." "  THE INSTALLATION STOPPED.") -ForegroundColor Red
    Write-Host "  $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ''
    Write-Host (T '  Tu peux relancer : ce qui est déjà fait sera repris.' '  You can run it again: what is already done will be reused.')
    if ($journal) {
        Write-Host (T "  Pour de l'aide, donne ce fichier à une IA comme Claude :" "  For help, give this file to an AI such as Claude:")
        Write-Host "  $(Join-Path $Dossier 'installation.log')"
    }
    $code = 1
} finally {
    if ($journal) { Stop-Transcript | Out-Null }
}
exit $code
