# 把老格式 .ppt 转成 .pptx（用本机 PowerPoint）。
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\convert_ppt.ps1 -Path a.ppt -Out b.pptx
#
# 老师给的课件里 .ppt 很常见，但 python-pptx 只认 .pptx。
# 如果 PowerPoint 已经开着（你自己在用），这里只借用、不退出。

param(
  [Parameter(Mandatory = $true)][string]$Path,
  [Parameter(Mandatory = $true)][string]$Out
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

$dir = Split-Path -Parent $Out
if ($dir -and -not (Test-Path -LiteralPath $dir)) {
  New-Item -ItemType Directory -Path $dir -Force | Out-Null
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
  $app.DisplayAlerts = 1
  $src = (Resolve-Path -LiteralPath $Path).Path
  $pres = $app.Presentations.Open($src, $true, $false, $false)
  # 24 = ppSaveAsOpenXMLPresentation
  $pres.SaveAs([System.IO.Path]::GetFullPath($Out), 24)
} finally {
  if ($pres) { try { $pres.Close() } catch {} }
  if (-not $running) { try { $app.Quit() } catch {} }
}

if (Test-Path -LiteralPath $Out) { "converted" } else { "failed" }
