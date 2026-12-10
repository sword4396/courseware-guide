# Windows 自带 OCR（Windows.Media.Ocr），零安装。
# 输出 JSON（逐词带坐标），行重组交给 Python 做。
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\win_ocr.ps1 -List
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\win_ocr.ps1 -Path a.png

param(
  [string]$Path,
  [switch]$List
)

$ErrorActionPreference = "Stop"
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

Add-Type -AssemblyName System.Runtime.WindowsRuntime
$g = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]

function Await($op, $t) {
  $k = $g.MakeGenericMethod($t).Invoke($null, @($op))
  $k.Wait(-1) | Out-Null
  $k.Result
}

[Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null

if ($List) {
  @{ languages = @([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages |
      ForEach-Object { $_.LanguageTag }) } | ConvertTo-Json -Compress
  exit 0
}

if (-not $Path) { throw "need -Path or -List" }
$full = (Resolve-Path -LiteralPath $Path).Path

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) {
  $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage(
    [Windows.Globalization.Language]::new("zh-Hans-CN"))
}
if ($null -eq $engine) { throw "no OCR engine available" }

$fs = [System.IO.File]::OpenRead($full)
try {
  $ras = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($fs)
  $dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($ras)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $bm = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $res = Await ($engine.RecognizeAsync($bm)) ([Windows.Media.Ocr.OcrResult])
} finally {
  if ($fs) { $fs.Dispose() }
}

$words = @()
foreach ($line in $res.Lines) {
  foreach ($w in $line.Words) {
    $r = $w.BoundingRect
    $words += [pscustomobject]@{
      t = $w.Text
      x = [int]$r.X
      y = [int]$r.Y
      w = [int]$r.Width
      h = [int]$r.Height
    }
  }
}

@{ width = [int]$dec.PixelWidth; height = [int]$dec.PixelHeight; words = $words } |
  ConvertTo-Json -Depth 4 -Compress
