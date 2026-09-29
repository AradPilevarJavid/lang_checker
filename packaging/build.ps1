$ErrorActionPreference = "Stop"

Set-Location (Join-Path $PSScriptRoot "..")

if (-not $env:LANG_CHECKER_CERT_THUMBPRINTS) {
    throw "Set LANG_CHECKER_CERT_THUMBPRINTS before building a release."
}
if (-not $env:LANG_CHECKER_SIGNTOOL) {
    throw "Set LANG_CHECKER_SIGNTOOL to the Windows SDK signtool.exe path."
}
if (-not $env:LANG_CHECKER_SIGN_CERT_THUMBPRINT) {
    throw "Set LANG_CHECKER_SIGN_CERT_THUMBPRINT to the installed signing certificate thumbprint."
}
if (-not $env:LANG_CHECKER_TIMESTAMP_URL) {
    throw "Set LANG_CHECKER_TIMESTAMP_URL to a trusted RFC 3161 timestamp service."
}
$allowedThumbprints = $env:LANG_CHECKER_CERT_THUMBPRINTS.Replace(",", ";").Split(";") |
    ForEach-Object { $_.Replace(" ", "").ToUpperInvariant() } |
    Where-Object { $_ }
$signingThumbprint = $env:LANG_CHECKER_SIGN_CERT_THUMBPRINT.Replace(" ", "").ToUpperInvariant()
if ($allowedThumbprints -notcontains $signingThumbprint) {
    throw "The signing certificate thumbprint must be included in LANG_CHECKER_CERT_THUMBPRINTS."
}

$version = (python packaging\prepare_release.py prepare).Trim()
if ($LASTEXITCODE -ne 0) { throw "Could not prepare release metadata." }

python -m pip install --upgrade pyinstaller
python -m pip install -r requirements.txt
python -m PyInstaller --clean --noconfirm packaging\lang_checker.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

$iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
if (-not $iscc) { throw "Inno Setup iscc.exe is required on PATH." }
& $iscc.Source "/DAppVersion=$version" "packaging\installer.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed." }

$installer = (Resolve-Path "dist\installer\LangChecker-$version-setup.exe").Path
& $env:LANG_CHECKER_SIGNTOOL sign /fd SHA256 /sha1 $env:LANG_CHECKER_SIGN_CERT_THUMBPRINT /tr $env:LANG_CHECKER_TIMESTAMP_URL /td SHA256 $installer
if ($LASTEXITCODE -ne 0) { throw "Authenticode signing failed." }
$signature = Get-AuthenticodeSignature -LiteralPath $installer
if ($signature.Status -ne "Valid") { throw "Windows rejected the signed installer: $($signature.Status)." }
if ($signature.SignerCertificate.Subject -ne "CN=Lang Checker") {
    throw "Installer signer subject is unexpected: $($signature.SignerCertificate.Subject)"
}
if ($signature.SignerCertificate.Thumbprint.Replace(" ", "").ToUpperInvariant() -ne $signingThumbprint) {
    throw "Signed installer certificate thumbprint does not match the selected signing certificate."
}

New-Item -ItemType Directory -Force "dist\release" | Out-Null
Copy-Item $installer "dist\release\LangChecker-$version-setup.exe" -Force
python packaging\prepare_release.py manifest `
    --installer "dist\release\LangChecker-$version-setup.exe" `
    --output "dist\release\update.json" `
    --base-url "https://github.com/AradPilevarJavid/lang_checker/releases/latest/download"
if ($LASTEXITCODE -ne 0) { throw "Could not generate update manifest." }

Write-Host "Release artifacts:"
Write-Host "  dist\release\LangChecker-$version-setup.exe"
Write-Host "  dist\release\update.json"
