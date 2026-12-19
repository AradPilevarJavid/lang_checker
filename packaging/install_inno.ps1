# Copyright 2026 Arad Pilevar
# SPDX-License-Identifier: Apache-2.0

$ErrorActionPreference = "Stop"
$url = "https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe"
$expected = "a549929319f9120716677c685535ca4671e4b937b5fdc87e2585f32d8eb30e8c"
$download = Join-Path $env:RUNNER_TEMP "innosetup-6.7.4.exe"
$target = Join-Path $env:RUNNER_TEMP "Inno Setup 6"
Invoke-WebRequest -Uri $url -OutFile $download
$actual = (Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $expected) { throw "Inno Setup download SHA-256 mismatch." }
$process = Start-Process -FilePath $download -ArgumentList @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=`"$target`"") -Wait -PassThru
if ($process.ExitCode -ne 0) { throw "Inno Setup installation failed: $($process.ExitCode)" }
$iscc = Join-Path $target "ISCC.exe"
if (-not (Test-Path -LiteralPath $iscc)) { throw "Inno Setup compiler is missing." }
"LANG_CHECKER_ISCC=$iscc" >> $env:GITHUB_ENV
