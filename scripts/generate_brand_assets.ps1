Add-Type -AssemblyName System.Drawing

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$AssetDir = Join-Path $ProjectRoot "assets"
$PngPath = Join-Path $AssetDir "brand.png"
$IcoPath = Join-Path $AssetDir "brand.ico"

if (-not (Test-Path $AssetDir)) {
    New-Item -ItemType Directory -Path $AssetDir | Out-Null
}

$size = 256
$bitmap = New-Object System.Drawing.Bitmap $size, $size
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$graphics.Clear([System.Drawing.Color]::FromArgb(255, 255, 255, 255))

$penOuter = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(46,116,255)), 14
$penMid = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(28,87,214)), 14
$penInner = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(100,164,255)), 12

foreach ($pen in @($penOuter, $penMid, $penInner)) {
    $pen.StartCap = [System.Drawing.Drawing2D.LineCap]::Round
    $pen.EndCap = [System.Drawing.Drawing2D.LineCap]::Round
    $pen.LineJoin = [System.Drawing.Drawing2D.LineJoin]::Round
}

$graphics.DrawLines($penOuter, @(
    [System.Drawing.Point]::new(36, 30),
    [System.Drawing.Point]::new(92, 196),
    [System.Drawing.Point]::new(128, 238),
    [System.Drawing.Point]::new(164, 196),
    [System.Drawing.Point]::new(220, 30)
))

$graphics.DrawLines($penMid, @(
    [System.Drawing.Point]::new(54, 52),
    [System.Drawing.Point]::new(101, 176),
    [System.Drawing.Point]::new(128, 208),
    [System.Drawing.Point]::new(155, 176),
    [System.Drawing.Point]::new(202, 52)
))

$graphics.DrawLines($penInner, @(
    [System.Drawing.Point]::new(72, 74),
    [System.Drawing.Point]::new(110, 154),
    [System.Drawing.Point]::new(128, 177),
    [System.Drawing.Point]::new(146, 154),
    [System.Drawing.Point]::new(184, 74)
))

$bitmap.Save($PngPath, [System.Drawing.Imaging.ImageFormat]::Png)

$icon = [System.Drawing.Icon]::FromHandle($bitmap.GetHicon())
$stream = [System.IO.File]::Open($IcoPath, [System.IO.FileMode]::Create)
$icon.Save($stream)
$stream.Close()

$graphics.Dispose()
$bitmap.Dispose()
$penOuter.Dispose()
$penMid.Dispose()
$penInner.Dispose()

Write-Host "Brand assets created:"
Write-Host "  $PngPath"
Write-Host "  $IcoPath"
