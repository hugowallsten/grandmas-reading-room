# Startar Högläsaren. Första gången skapas miljön och rösterna hämtas.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
  throw "Python saknas. Installera Python 3.11 eller nyare och kryssa i Add python.exe to PATH."
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
  throw "Node saknas. Installera Node.js 20 eller nyare och öppna PowerShell igen."
}

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
  Write-Host "Skapar Python-miljön..."
  py -3 -m venv .venv
}
Write-Host "Kontrollerar läsning, röster och avlyssning..."
& $python -m pip install -e ".[voices,hearing]"
& $python -m skald.cli download-voices

Set-Location (Join-Path $root "desktop")
if (-not (Test-Path "node_modules")) {
  Write-Host "Installerar fönstret..."
  npm install
}
Write-Host "Öppnar Högläsaren..."
npm start
