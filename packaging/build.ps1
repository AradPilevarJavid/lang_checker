# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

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
if (-not $env:LANG_CHECKER_RELEASE_TAG) {
    Write-Warning "LANG_CHECKER_RELEASE_TAG is not set; local builds are not tag-validated."
} elseif ($env:LANG_CHECKER_RELEASE_TAG -ne "v$version") {
    throw "Release tag $($env:LANG_CHECKER_RELEASE_TAG) does not match project version v$version."
}

uv sync --frozen --group build
if ($LASTEXITCODE -ne 0) { throw "Could not install locked build dependencies." }
uv run --frozen python packaging\check_licenses.py
if ($LASTEXITCODE -ne 0) { throw "License inventory check failed." }
uv run --frozen --group build python packaging\check_build_licenses.py
if ($LASTEXITCODE -ne 0) { throw "Build license inventory check failed." }
uv run --frozen --group build python -m PyInstaller --clean --noconfirm packaging\lang_checker.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }
uv run --frozen --group build python packaging\verify_release.py --pyinstaller dist\LangChecker\LangChecker.exe
if ($LASTEXITCODE -ne 0) { throw "PyInstaller content verification failed." }

$iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
$isccPath = if ($env:LANG_CHECKER_ISCC) {
    $env:LANG_CHECKER_ISCC
} elseif ($iscc) {
    $iscc.Source
} else {
    $candidates = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles}\Inno Setup 6\ISCC.exe"
    )
    $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $isccPath) { throw "Inno Setup ISCC.exe was not found." }
& $isccPath "/DAppVersion=$version" "packaging\installer.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed." }
uv run --frozen --group build python packaging\verify_release.py --installer "dist\installer\LangChecker-$version-setup.exe"
if ($LASTEXITCODE -ne 0) { throw "Installer content verification failed." }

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
Copy-Item "sbom\runtime.cdx.json" "dist\release\runtime.cdx.json" -Force
python packaging\prepare_release.py manifest `
    --installer "dist\release\LangChecker-$version-setup.exe" `
    --output "dist\release\update.json" `
    --base-url "https://github.com/AradPilevarJavid/lang_checker/releases/latest/download"
if ($LASTEXITCODE -ne 0) { throw "Could not generate update manifest." }
$manifest = Get-Content "dist\release\update.json" -Raw | ConvertFrom-Json
if ($manifest.version -ne $version) { throw "Manifest version does not match project version." }
if ($manifest.installer_url -notlike "*LangChecker-$version-setup.exe") {
    throw "Manifest installer URL does not match the release installer."
}

Write-Host "Release artifacts:"
Write-Host "  dist\release\LangChecker-$version-setup.exe"
Write-Host "  dist\release\update.json"
Write-Host "  dist\release\runtime.cdx.json"
