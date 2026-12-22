# Sauvegarde ou restaure le code d'Autofill (pas les enregistrements, ni les modèles).
#   sauvegarde.ps1                        crée sauvegardes\<date>
#   sauvegarde.ps1 -Nom avant_theme       ajoute un nom à la date
#   sauvegarde.ps1 -Restaurer             propose la liste et remet la version choisie
#   sauvegarde.ps1 -Restaurer -Nom <nom du dossier>   sans poser de question
param(
    [string]$Dossier = (Split-Path $PSScriptRoot -Parent),
    [string]$Nom = '',
    [switch]$Restaurer
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
. (Join-Path $PSScriptRoot 'langue.ps1')
if (-not $env:AUTOFILL_LANGUE) { Set-LangueAutofill (Get-LangueAutofill $Dossier) }
$Sauvegardes = Join-Path $Dossier 'sauvegardes'
$Exclus = '.venv', '.cache_installation', 'ffmpeg', 'modeles', 'Enregistrements',
          'sauvegardes', '__pycache__', 'journal.txt', 'installation.log', 'installation_pip.log'

function New-Sauvegarde($suffixe) {
    $nomDossier = Get-Date -Format 'yyyy-MM-dd_HH\hmm\mss'
    if ($suffixe) { $nomDossier += "_$suffixe" }
    $cible = Join-Path $Sauvegardes $nomDossier
    New-Item -ItemType Directory $cible | Out-Null
    Get-ChildItem -LiteralPath $Dossier -Force | Where-Object Name -notin $Exclus |
        Copy-Item -Destination $cible -Recurse
    Write-Host (T "  Sauvegarde créée : sauvegardes\$nomDossier" "  Backup created: sauvegardes\$nomDossier")
}

if (-not $Restaurer) { New-Sauvegarde $Nom; return }

$liste = @(Get-ChildItem -LiteralPath $Sauvegardes -Directory -ErrorAction SilentlyContinue | Sort-Object Name)
if (-not $liste) { Write-Host (T '  Aucune sauvegarde.' '  No backup.'); return }
if ($Nom) {
    $choisie = $liste | Where-Object Name -eq $Nom
} else {
    Write-Host (T '  Ferme Autofill avant de continuer. Sauvegardes disponibles :' '  Close Autofill before you continue. Available backups:')
    for ($i = 0; $i -lt $liste.Count; $i++) { Write-Host "   $($i + 1). $($liste[$i].Name)" }
    $r = Read-Host (T '  Numéro à restaurer (Entrée pour annuler)' '  Number to restore (Enter to cancel)')
    if ($r -match '^\d{1,4}$' -and [int]$r -ge 1 -and [int]$r -le $liste.Count) { $choisie = $liste[[int]$r - 1] }
}
if (-not $choisie) { Write-Host (T "  Rien n'a été changé." "  Nothing was changed."); return }
New-Sauvegarde 'avant_restauration'
Get-ChildItem -LiteralPath $choisie.FullName -Force | Copy-Item -Destination $Dossier -Recurse -Force
Write-Host (T "  Version restaurée : $($choisie.Name)" "  Version restored: $($choisie.Name)")
