$ErrorActionPreference = "Stop"

Set-Location (Join-Path $PSScriptRoot "..")

python -m pip install --upgrade pyinstaller
python -m pip install -r requirements.txt
python -m PyInstaller --clean --noconfirm packaging\lang_checker.spec

Write-Host "Executable created at dist\LangChecker\LangChecker.exe"
Write-Host "Compile packaging\installer.iss with Inno Setup to create the installer."
