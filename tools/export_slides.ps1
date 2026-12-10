# 把 PPT 每一页导出成 PNG（用本机 PowerPoint）。
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\export_slides.ps1 -Path a.pptx -OutDir out
#
# 注意：如果 PowerPoint 已经开着（你自己在用），这里只借用、不退出；
# 只有我们自己启动的实例才会 Quit。

param(
  [Parameter(Mandatory = $true)][string]$Path,
  [Parameter(Mandatory = $true)][string]$OutDir,
  [int]$Width = 1600,
  [int]$Height = 900
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

if (-not (Test-Path -LiteralPath $OutDir)) {
  New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
}

$running = $false
try {
  $app = [Runtime.InteropServices.Marshal]::GetActiveObject("PowerPoint.Application")
  $running = $true
} catch {
  $app = New-Object -ComObject PowerPoint.Application
}

$pres = $null
try {
  $app.DisplayAlerts = 1   # ppAlertsNone
  $pres = $app.Presentations.Open((Resolve-Path -LiteralPath $Path).Path, $true, $false, $false)
  $pres.Export((Resolve-Path -LiteralPath $OutDir).Path, "PNG", $Width, $Height)
} finally {
  if ($pres) { try { $pres.Close() } catch {} }
  if (-not $running) { try { $app.Quit() } catch {} }
}

$n = (Get-ChildItem -LiteralPath $OutDir -Filter *.PNG -ErrorAction SilentlyContinue).Count
"exported $n"
