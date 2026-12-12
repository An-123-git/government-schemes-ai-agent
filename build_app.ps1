# Builds the Windows app and its installer: dist\GovSchemesAI-Setup.exe
# Created by Anish CodeLab
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python -m pip install -r requirements-desktop.txt

# 1) The app itself
python -m PyInstaller --noconfirm --clean --windowed `
  --name GovSchemesAI `
  --icon images\icon.ico `
  --add-data "app.py;." --add-data "agent.py;." --add-data "schemes.py;." --add-data "memory.py;." --add-data "voice.py;." --add-data "scheme_help.py;." --add-data "languages.py;." --add-data "bhashini.py;." `
  --add-data "images;images" --add-data "voice_component;voice_component" --add-data ".streamlit\config.toml;.streamlit" `
  --collect-all streamlit --collect-all altair --collect-all anthropic --collect-all webview `
  --copy-metadata streamlit `
  --hidden-import pandas --hidden-import sqlite3 --hidden-import win_install `
  desktop_app.py

# 2) Pack the app into the installer
if (Test-Path build\payload.zip) { Remove-Item build\payload.zip }
python -c "import shutil; shutil.make_archive('build/payload', 'zip', 'dist/GovSchemesAI')"

python -m PyInstaller --noconfirm --onefile --windowed `
  --name GovSchemesAI-Setup `
  --icon images\icon.ico `
  --add-data "build\payload.zip;." --add-data "images\icon.ico;images" --add-data "images\icon.png;images" `
  setup_wizard.py

Write-Host ""
Write-Host "Done. Your installer is: dist\GovSchemesAI-Setup.exe" -ForegroundColor Green
