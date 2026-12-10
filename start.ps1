# 在 PowerShell 里启动（双击 run.cmd 没反应时用这个）
#
# 右键这个文件 →「使用 PowerShell 运行」
# 或者在 PowerShell 里：  powershell -ExecutionPolicy Bypass -File .\start.ps1

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"

Write-Host ""
Write-Host "  正在找 Python..." -ForegroundColor Cyan

$candidates = @(
  "python",
  "py -3",
  "$env:USERPROFILE\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
)

$python = $null
foreach ($c in $candidates) {
  $parts = $c.Split(" ")
  $exe = $parts[0]
  $rest = if ($parts.Length -gt 1) { $parts[1..($parts.Length-1)] } else { @() }
  try {
    & $exe @rest -c "import sys" 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $python = $c; break }
  } catch { }
}

if (-not $python) {
  Write-Host ""
  Write-Host "  [x] 没找到 Python。" -ForegroundColor Red
  Write-Host "      装一个 Python 3.9 以上版本，安装时勾上 Add python.exe to PATH"
  Write-Host "      地址：https://www.python.org/downloads/"
  Write-Host ""
  Read-Host "  按回车关闭"
  exit 1
}

Write-Host "  用这个 Python：$python" -ForegroundColor Green
Write-Host "  启动中，浏览器会自动打开..." -ForegroundColor Cyan
Write-Host "  （这个窗口别关，关了服务就停了）"
Write-Host ""

$parts = $python.Split(" ")
$exe = $parts[0]
$rest = if ($parts.Length -gt 1) { $parts[1..($parts.Length-1)] } else { @() }
& $exe @rest "src\server.py"

Write-Host ""
Write-Host "  服务已停止。"
Read-Host "  按回车关闭"
