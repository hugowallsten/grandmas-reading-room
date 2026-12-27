# Puts a shortcut with Grandma's icon and name on the desktop. Safe to run again.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$desktop = [Environment]::GetFolderPath("Desktop")
$link = Join-Path $desktop "Grandma's Reading Room.lnk"
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$shortcut.TargetPath = Join-Path $PSHOME "powershell.exe"
$shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Minimized -File `"$(Join-Path $PSScriptRoot 'start.ps1')`""
$shortcut.WorkingDirectory = $root
$shortcut.IconLocation = (Join-Path $root "desktop\electron\icon.ico") + ",0"
$shortcut.Description = "Grandma's Reading Room"
$shortcut.Save()
Write-Host "Shortcut created: $link"
