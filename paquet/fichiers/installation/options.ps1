# Options de l'installateur : leur poids, leurs dépendances et la fenêtre de choix.
# Les poids sont en Go sur le disque, mesurés sur une vraie installation.
# Si une bibliothèque change, mesure de nouveau.

$PoidsBase = 0.5
$OptionsAutofill = @(
    [pscustomobject]@{
        Code = 'transcription'; Poids = 1.8; Besoin = @(); Nvidia = $false
        Nom = T 'Transcription' 'Transcription'
        Texte = T "Écrit le texte de tes enregistrements, ou d'un fichier audio ou vidéo." 'Writes the text of your recordings, or of an audio or video file.'
    }
    [pscustomobject]@{
        Code = 'nvidia'; Poids = 1.9; Besoin = @('transcription'); Nvidia = $true
        Nom = T 'Transcription rapide (carte NVIDIA)' 'Fast transcription (NVIDIA card)'
        Texte = T 'Environ 8 fois plus rapide sur notre PC de test (RTX 3060).' 'About 8 times faster on our test PC (RTX 3060).'
    }
    [pscustomobject]@{
        Code = 'voix'; Poids = 1.2; Besoin = @('transcription'); Nvidia = $false
        Nom = T 'Séparer les voix (3 personnes ou plus)' 'Tell voices apart (3 people or more)'
        Texte = T 'Demande un compte gratuit Hugging Face. Tout est expliqué.' 'Needs a free Hugging Face account. Everything is explained.'
    }
    [pscustomobject]@{
        Code = 'voix-nvidia'; Poids = 1.7; Besoin = @('transcription', 'nvidia', 'voix'); Nvidia = $true
        Nom = T 'Séparer les voix plus vite (carte NVIDIA)' 'Tell voices apart faster (NVIDIA card)'
        Texte = T 'Utile pour de longs enregistrements à 3 personnes ou plus.' 'Useful for long recordings with 3 people or more.'
    }
)

function Get-OptionsInstallees($dossier) {
    $paquets = Join-Path $dossier '.venv\Lib\site-packages'
    if ((Test-Path -LiteralPath "$paquets\faster_whisper") -and
        (Test-Path -LiteralPath "$dossier\modeles\large-v3-turbo\model.bin")) { 'transcription' }
    if (Test-Path -LiteralPath "$paquets\nvidia\cublas\bin") { 'nvidia' }
    if ((Test-Path -LiteralPath "$paquets\pyannote\audio") -and
        (Test-Path -LiteralPath "$dossier\modeles\voix\complet")) { 'voix' }
    if (Test-Path -LiteralPath "$paquets\nvidia\cu13\bin") { 'voix-nvidia' }
}

function Complete-Options($codes) {
    <# Ajoute ce dont les options choisies ont besoin, dans l'ordre d'installation. #>
    $tout = @($codes) + @($OptionsAutofill | Where-Object Code -in $codes | ForEach-Object { $_.Besoin })
    @($OptionsAutofill | Where-Object Code -in $tout | ForEach-Object Code)
}

function Get-PoidsAjoute($codes, $installees, [bool]$basePresente) {
    $total = if ($basePresente) { 0 } else { $PoidsBase }
    foreach ($o in $OptionsAutofill) {
        if ($o.Code -in $codes -and $o.Code -notin $installees) { $total += $o.Poids }
    }
    $total
}

function Get-PlaceNecessaire($poids) {
    # Pendant l'installation, les fichiers téléchargés s'ajoutent un moment.
    if ($poids) { $poids * 1.6 + 0.5 } else { 0 }
}

function Format-Go($valeur) {
    # « {0:N1} » suit la langue de Windows : on impose celle de l'installateur.
    $culture = [Globalization.CultureInfo]::GetCultureInfo((T 'fr-FR' 'en-US'))
    ([double]$valeur).ToString('N1', $culture) + (T ' Go' ' GB')
}

function New-FenetreOptions($dossier, $installees, $cochees, [bool]$basePresente, [double]$libre, [bool]$carte) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    [Windows.Forms.Application]::EnableVisualStyles()
    $f = New-Object Windows.Forms.Form
    $f.Text = T "Autofill : que veux-tu installer ?" 'Autofill: what do you want to install?'
    $f.Font = New-Object Drawing.Font 'Segoe UI', 10
    $f.AutoScaleMode = 'Dpi'
    $f.FormBorderStyle = 'FixedDialog'
    $f.MaximizeBox = $false
    $f.MinimizeBox = $false
    $f.StartPosition = 'CenterScreen'
    $f.TopMost = $true  # ne reste pas cachée derrière la console
    $f.ClientSize = New-Object Drawing.Size 640, 480
    $f.BackColor = 'White'

    $cases = [ordered]@{}
    $etat = @{ Occupe = $false }
    $y = 18
    $lignes = @([pscustomobject]@{
        Code = 'base'; Poids = $PoidsBase; Nvidia = $false
        Nom = T "Autofill : enregistrement, captures d'écran, SnipText" 'Autofill: recording, screenshots, SnipText'
        Texte = T 'La base, toujours installée. Crée les MP3 et les MP4.' 'The base, always installed. Creates the MP3 and MP4 files.'
    }) + $OptionsAutofill
    foreach ($o in $lignes) {
        $present = if ($o.Code -eq 'base') { $basePresente } else { $o.Code -in $installees }
        $c = New-Object Windows.Forms.CheckBox
        $c.Text = $o.Nom
        $c.Tag = $o.Code
        $c.Font = New-Object Drawing.Font 'Segoe UI', 10, ([Drawing.FontStyle]::Bold)
        $c.SetBounds(20, $y, 470, 26)
        $c.Checked = $present -or $o.Code -eq 'base' -or $o.Code -in $cochees
        $texte = $o.Texte
        # Une option installée reste cochée : cette fenêtre ajoute, elle ne retire rien.
        if ($present -or $o.Code -eq 'base') { $c.Enabled = $false }
        elseif ($o.Nvidia -and -not $carte) {
            $c.Enabled = $false
            $texte = T 'Aucune carte NVIDIA trouvée sur ce PC.' 'No NVIDIA card found on this PC.'
        }
        $p = New-Object Windows.Forms.Label
        $p.Text = if ($present) { T 'installé' 'installed' } else { Format-Go $o.Poids }
        $p.TextAlign = 'MiddleRight'
        $p.SetBounds(495, $y, 125, 26)
        $t = New-Object Windows.Forms.Label
        $t.Text = $texte
        $t.ForeColor = 'DimGray'
        $t.SetBounds(38, $y + 27, 580, 24)
        $f.Controls.AddRange(@($c, $p, $t))
        if ($o.Code -ne 'base') { $cases[$o.Code] = $c }
        $y += 66
    }

    $total = New-Object Windows.Forms.Label
    $total.Name = 'total'
    $total.Font = New-Object Drawing.Font 'Segoe UI', 11, ([Drawing.FontStyle]::Bold)
    $total.SetBounds(20, 358, 600, 26)
    $place = New-Object Windows.Forms.Label
    $place.Name = 'place'
    $place.SetBounds(20, 384, 600, 24)
    $ou = New-Object Windows.Forms.Label
    $ou.Text = (T 'Dossier : ' 'Folder: ') + $dossier
    $ou.AutoEllipsis = $true
    $ou.ForeColor = 'DimGray'
    $ou.SetBounds(20, 408, 600, 22)
    $ok = New-Object Windows.Forms.Button
    $ok.Name = 'installer'
    $ok.Text = T 'Installer' 'Install'
    $ok.DialogResult = 'OK'
    $ok.SetBounds(490, 436, 130, 34)
    $non = New-Object Windows.Forms.Button
    $non.Text = T 'Annuler' 'Cancel'
    $non.DialogResult = 'Cancel'
    $non.SetBounds(350, 436, 130, 34)
    $f.Controls.AddRange(@($total, $place, $ou, $ok, $non))
    $f.AcceptButton = $ok
    $f.CancelButton = $non

    $calculer = {
        $codes = @($cases.Values | Where-Object Checked | ForEach-Object Tag)
        $poids = Get-PoidsAjoute $codes $installees $basePresente
        $besoin = Get-PlaceNecessaire $poids
        $total.Text = (T "Poids de l'installation : " 'Installation size: ') + (Format-Go $poids)
        $place.Text = (T 'Place libre : {0}. Pendant l''installation, il en faut {1}.' 'Free space: {0}. During the installation, {1} is needed.') -f (Format-Go $libre), (Format-Go $besoin)
        $assez = $libre -ge $besoin
        $place.ForeColor = if ($assez) { 'DimGray' } else { 'Firebrick' }
        $ok.Enabled = $assez
    }.GetNewClosure()
    $changer = {
        param($case)
        if ($etat.Occupe) { return }
        $etat.Occupe = $true
        if ($case.Checked) {
            # Cocher une option coche aussi ce dont elle a besoin.
            foreach ($b in ($OptionsAutofill | Where-Object Code -eq $case.Tag).Besoin) { $cases[$b].Checked = $true }
        } else {
            # Décocher une option décoche celles qui ne marchent pas sans elle.
            foreach ($o in $OptionsAutofill) {
                if ($case.Tag -in $o.Besoin -and $cases[$o.Code].Enabled) { $cases[$o.Code].Checked = $false }
            }
        }
        $etat.Occupe = $false
        & $calculer
    }.GetNewClosure()
    foreach ($c in $cases.Values) { $c.add_CheckedChanged({ & $changer $this }.GetNewClosure()) }
    & $calculer
    $f | Add-Member NoteProperty Cases $cases
    $f
}

function Read-Options {
    <# Ouvre la fenêtre. Renvoie les codes choisis, ou $null si la personne annule. #>
    $f = New-FenetreOptions @args
    try {
        if ($f.ShowDialog() -ne 'OK') { return $null }
        return , @($f.Cases.Values | Where-Object Checked | ForEach-Object Tag)
    } finally { $f.Dispose() }
}
