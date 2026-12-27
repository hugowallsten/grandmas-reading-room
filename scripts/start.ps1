# Starts Grandma's Reading Room (Mormors Läsesal). The first run creates the environment and downloads Piper. Two voices are included.
# Messages are in Swedish on a Swedish Windows, otherwise in English.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$swedish = (Get-UICulture).Name -like "sv*"
function Say([string]$en, [string]$sv) {
  if ($swedish) { return $sv }
  return $en
}

# PowerShell does not stop when a program fails, so every step that matters checks its exit code.
function Check([string]$en, [string]$sv) {
  if ($LASTEXITCODE -ne 0) { throw (Say $en $sv) }
}

# "py" is the Python launcher. Without it, "python" works too.
function Find-Python {
  foreach ($candidate in @(@("py", "-3"), @("python"), @("python3"))) {
    $exe = $candidate[0]
    $pre = @($candidate | Select-Object -Skip 1)
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    try { & $exe @pre -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" 2>$null } catch { continue }
    if ($LASTEXITCODE -eq 0) { return ,$candidate }
  }
  return $null
}

$python = Join-Path $root ".venv\Scripts\python.exe"
$ready = $false
if (Test-Path $python) {
  try { & $python -c "import sys" 2>$null; $ready = ($LASTEXITCODE -eq 0) } catch { $ready = $false }
}
if (-not $ready) {
  $found = Find-Python
  if (-not $found) {
    throw (Say "Python 3.11 or newer is missing. Install it from python.org and tick Add python.exe to PATH." "Python 3.11 eller nyare saknas. Installera från python.org och kryssa i Add python.exe to PATH.")
  }
  Write-Host (Say "Creating the Python environment..." "Skapar Python-miljön...")
  $exe = $found[0]
  $pre = @($found | Select-Object -Skip 1)
  & $exe @pre -m venv --clear .venv
  Check "Could not create the Python environment." "Python-miljön gick inte att skapa."
}

if (-not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm -ErrorAction SilentlyContinue)) {
  throw (Say "Node is missing. Install Node.js 22 or newer from nodejs.org and try again." "Node saknas. Installera Node.js 22 eller nyare från nodejs.org och försök igen.")
}
$node = [version]((node --version).TrimStart("v").Split("-")[0])
if ($node -lt [version]"22.12.0") {
  throw (Say "Node $node is too old. Install Node.js 22 or newer from nodejs.org." "Node $node är för gammal. Installera Node.js 22 eller nyare från nodejs.org.")
}

Write-Host (Say "Checking reading and listening..." "Kontrollerar läsning och avlyssning...")
& $python -m pip install --disable-pip-version-check -q -e ".[hearing]"
if ($LASTEXITCODE -ne 0) {
  Write-Warning (Say "Listening could not be installed. Continuing without it." "Avlyssningen gick inte att installera. Fortsätter utan den.")
  & $python -m pip install --disable-pip-version-check -q -e .
  Check "Installation failed. Check the internet connection and try again." "Installationen misslyckades. Kontrollera internet och försök igen."
}
# Piper (GPL-3.0) is a separate program. It gets its own folder and is not part of this app.
$piper = Join-Path $root ".piper\Scripts\python.exe"
if (-not (Test-Path (Join-Path $root ".piper\Lib\site-packages\flask"))) {
  Write-Host (Say "Downloading Piper, the program that speaks the voices..." "Hämtar Piper, programmet som läser med rösterna...")
  & $python -m venv --clear .piper
  if (Test-Path $piper) { & $piper -m pip install --disable-pip-version-check -q "piper-tts[http]>=1.5" }
  if ($LASTEXITCODE -ne 0) {
    Write-Warning (Say "Piper could not be downloaded. Continuing with the Windows voices." "Piper gick inte att hämta. Fortsätter med Windows röster.")
  }
}

Set-Location (Join-Path $root "desktop")
# cli.js saknas efter en avbruten installation, även om mappen node_modules finns.
if (-not (Test-Path "node_modules\electron\cli.js")) {
  Write-Host (Say "Installing the window..." "Installerar fönstret...")
  npm install
  Check "The window could not be installed. Check the internet connection and try again." "Fönstret gick inte att installera. Kontrollera internet och försök igen."
}
Write-Host (Say "Opening Grandma's Reading Room..." "Öppnar Mormors Läsesal...")
npm start
Check "The window closed with an error." "Fönstret stängdes med ett fel."
