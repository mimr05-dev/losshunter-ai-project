# Builds the Windows installer: dist\LossHunterAI-Setup-<version>.exe
# Run on Windows in PowerShell from the project folder:
#   .\installer\build_windows.ps1 -Version 1.0.0
# Needs Python 3.12, Node.js 22 and Inno Setup 6 (https://jrsoftware.org/isdl.php).
param([string]$Version = "1.0.0", [string]$Python = "python")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Run($Command, $Arguments) {
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Command $($Arguments -join ' ') failed with exit code $LASTEXITCODE" }
}

Write-Host "== 1/3 Build the website (nuxt build)"
Push-Location web
Run "npm" @("ci", "--no-audit", "--no-fund")
Run "npm" @("run", "build")
Pop-Location

Write-Host "== 2/3 Bundle Python, the backend, PostgreSQL and Node.js (PyInstaller)"
Run $Python @("-m", "pip", "install", "--upgrade", "pip")
Run $Python @("-m", "pip", "install", "-r", "installer/requirements-desktop.txt")
Run $Python @("-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", "build/pyinstaller", "--workpath", "build/work", "installer/losshunter.spec")

Write-Host "== 3/3 Make the installer (Inno Setup)"
$Iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) { throw "Inno Setup 6 not found. Install it from https://jrsoftware.org/isdl.php or: choco install innosetup" }
Run $Iscc @("/DMyAppVersion=$Version", "installer\windows\LossHunterAI.iss")
Write-Host "Built dist\LossHunterAI-Setup-$Version.exe"
