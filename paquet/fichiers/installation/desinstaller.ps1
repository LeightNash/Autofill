# Retire Autofill. Garde toujours les enregistrements et les sauvegardes du code.
param([switch]$SansQuestion)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$Dossier = Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'langue.ps1')
Set-LangueAutofill (Get-LangueAutofill $Dossier)
$Garder = 'Enregistrements', 'sauvegardes'

if (-not (Test-Path -LiteralPath (Join-Path $Dossier 'app.py')) -or
    -not (Test-Path -LiteralPath (Join-Path $Dossier 'ffmpeg'))) {
    Write-Host (T "  Ce dossier n'est pas une installation d'Autofill. Je ne touche à rien." "  This folder is not an Autofill installation. Nothing was touched.")
    exit 1
}
Write-Host (T "  Je vais supprimer Autofill de : $Dossier" "  Autofill will be deleted from: $Dossier")
Write-Host (T '  Je garde les dossiers Enregistrements et sauvegardes.' '  The Enregistrements (recordings) and sauvegardes (backups) folders are kept.')
Write-Host (T "  Python reste sur le PC : d'autres logiciels peuvent s'en servir. Tu peux le" "  Python stays on the PC, since other software may use it. You can remove")
Write-Host (T '  retirer dans Paramètres > Applications.' '  it in Settings > Apps.')
if (-not $SansQuestion) {
    $r = Read-Host (T '  Ferme Autofill, puis tape OUI pour confirmer' '  Close Autofill, then type YES to confirm')
    if ($r.Trim() -notin 'OUI', 'YES') { Write-Host (T "  Rien n'a été supprimé." "  Nothing was deleted."); exit 0 }
}

$shell = New-Object -ComObject WScript.Shell
foreach ($rep in [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) {
    Get-ChildItem -LiteralPath $rep -Filter 'Autofill*.lnk' |
        Where-Object { $shell.CreateShortcut($_.FullName).WorkingDirectory -eq $Dossier } |
        Remove-Item -Force
}
Set-Location $env:SystemRoot
Get-ChildItem -LiteralPath $Dossier -Force | Where-Object Name -notin $Garder |
    Remove-Item -Recurse -Force
if (-not (Get-ChildItem -LiteralPath $Dossier -Force)) { Remove-Item -LiteralPath $Dossier }
Write-Host (T '  Autofill est retiré.' '  Autofill is removed.')
