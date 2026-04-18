param(
    [string]$PythonExe = "C:\Users\AUTOMATION\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VendorPath = Join-Path $ProjectRoot ".vendor"
$SourcePath = Join-Path $ProjectRoot "src"
$OutputPath = Join-Path $ProjectRoot "dist"
$BuildPath = Join-Path $ProjectRoot "build"
$IconPath = Join-Path $ProjectRoot "assets\brand.ico"

if (-not (Test-Path $PythonExe)) {
    throw "Python executable not found: $PythonExe"
}

if (-not (Test-Path $IconPath)) {
    & (Join-Path $ProjectRoot "scripts\generate_brand_assets.ps1")
}

$env:PYTHONPATH = "$VendorPath;$SourcePath"

& $PythonExe -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name "can-dbc-checker" `
    --icon $IconPath `
    --paths $VendorPath `
    --paths $SourcePath `
    --hidden-import "can.io.blf" `
    --hidden-import "tkinter" `
    --collect-submodules "can" `
    --collect-submodules "cantools" `
    --specpath $ProjectRoot `
    --distpath $OutputPath `
    --workpath $BuildPath `
    "$SourcePath\\can_dbc_checker_gui.py"

Write-Host ""
Write-Host "Build done:"
Write-Host "  $OutputPath\\can-dbc-checker.exe"
