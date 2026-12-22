# Vérifie que le paquet ne contient rien de personnel, puis crée le zip à envoyer.
param([string]$Version = '1.0')
$ErrorActionPreference = 'Stop'
$paquet = Join-Path $PSScriptRoot 'paquet'
$fichiers = Get-ChildItem -LiteralPath $paquet -Recurse -Force

$interdits = '.venv', 'modeles', 'ffmpeg', 'Enregistrements', 'sauvegardes', '__pycache__',
             'reglages.ini', 'journal.txt', '.cache_installation', 'installation.log', 'installation_pip.log'
$trouves = @($fichiers | Where-Object { $_.Name -in $interdits -or $_.Extension -in '.lnk', '.wav', '.mp3', '.mp4', '.TMP' })
# Jetons, adresses mail et nom d'utilisateur de ce PC.
$motifs = 'hf_[A-Za-z0-9]{20,}', '[\w.+-]+@(gmail|hotmail|outlook|yahoo|icloud|proton)\.', [regex]::Escape($env:USERNAME),
          [regex]::Escape((Split-Path $PSScriptRoot -Parent))
$textes = $fichiers | Where-Object { $_.Extension -in '.py', '.ps1', '.bat', '.md', '.txt' }
$suspects = @($textes | Select-String -Pattern $motifs)
if ($trouves -or $suspects) {
    $trouves | ForEach-Object { Write-Host "Fichier en trop : $($_.FullName)" }
    $suspects | ForEach-Object { Write-Host "Texte suspect : $($_.Path):$($_.LineNumber)" }
    throw 'Le zip n''a pas été créé.'
}
$zip = Join-Path $PSScriptRoot "Autofill-$Version.zip"
$temp = Join-Path ([IO.Path]::GetTempPath()) "autofill_zip_$PID"
$dossier = Join-Path $temp "Autofill-$Version"
New-Item -ItemType Directory $dossier | Out-Null
try {
    Get-ChildItem -LiteralPath $paquet -Force | Copy-Item -Destination $dossier -Recurse
    Compress-Archive -LiteralPath $dossier -DestinationPath $zip -Force
} finally { Remove-Item -LiteralPath $temp -Recurse -Force }
Write-Host "Créé : $zip ($([math]::Round((Get-Item -LiteralPath $zip).Length / 1KB)) Ko)"
