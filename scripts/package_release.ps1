param(
    [string]$Version = "2026.04.17"
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DistExe = Join-Path $ProjectRoot "dist\can-dbc-checker.exe"
$ReleaseRoot = Join-Path $ProjectRoot "release"
$BundleName = "can-dbc-checker-windows-$Version"
$BundleDir = Join-Path $ReleaseRoot $BundleName
$ZipPath = Join-Path $ReleaseRoot "$BundleName.zip"

if (-not (Test-Path $DistExe)) {
    throw "Executable not found: $DistExe"
}

if (Test-Path $BundleDir) {
    Remove-Item -LiteralPath $BundleDir -Recurse -Force
}

if (Test-Path $ZipPath) {
    Remove-Item -LiteralPath $ZipPath -Force
}

New-Item -ItemType Directory -Path $BundleDir | Out-Null
New-Item -ItemType Directory -Path (Join-Path $BundleDir "output_example") | Out-Null
New-Item -ItemType Directory -Path (Join-Path $BundleDir "branding") | Out-Null

Copy-Item -LiteralPath $DistExe -Destination (Join-Path $BundleDir "can-dbc-checker.exe")
Copy-Item -LiteralPath (Join-Path $ProjectRoot "README-Team.md") -Destination (Join-Path $BundleDir "README.txt")
Copy-Item -LiteralPath (Join-Path $ProjectRoot "REPORT_NOTES.txt") -Destination (Join-Path $BundleDir "REPORT_NOTES.txt")
Copy-Item -LiteralPath (Join-Path $ProjectRoot "assets\brand_logo.svg") -Destination (Join-Path $BundleDir "branding\brand_logo.svg")
if (Test-Path (Join-Path $ProjectRoot "assets\brand.png")) {
    Copy-Item -LiteralPath (Join-Path $ProjectRoot "assets\brand.png") -Destination (Join-Path $BundleDir "branding\brand.png")
}

@"
This folder is where CSV and HTML reports will be exported.

Expected outputs:
- report.html
- summary.csv
- channel_mapping.csv
- message_pass.csv
- message_fail.csv
- signal_pass.csv
- signal_fail.csv
- issues.csv
"@ | Set-Content -LiteralPath (Join-Path $BundleDir "output_example\README.txt") -Encoding ASCII

Compress-Archive -Path $BundleDir -DestinationPath $ZipPath

Write-Host ""
Write-Host "Release bundle created:"
Write-Host "  Folder: $BundleDir"
Write-Host "  Zip   : $ZipPath"
