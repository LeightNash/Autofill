# Langue des scripts : français ou anglais. T choisit entre les deux textes.
function T($fr, $en) { if ($env:AUTOFILL_LANGUE -eq 'en') { $en } else { $fr } }

function Set-LangueAutofill($code) {
    $env:AUTOFILL_LANGUE = $code  # lu aussi par voix.py et verifier.py
}

function Get-LangueAutofill($dossier) {
    <# Langue choisie dans Autofill, sinon celle de Windows. #>
    $ini = Join-Path $dossier 'reglages.ini'
    if (Test-Path -LiteralPath $ini) {
        $ligne = Select-String -LiteralPath $ini -Pattern '^langue=(fr|en)\s*$' | Select-Object -First 1
        if ($ligne) { return $ligne.Matches[0].Groups[1].Value }
    }
    if ((Get-UICulture).TwoLetterISOLanguageName -eq 'fr') { 'fr' } else { 'en' }
}
