# 一键：data\chat.csv + data\weekly_focus.json → output\chronicle\月志-*.html
#
# 用法（在项目根目录开 PowerShell）：
#   .\wechat-group-chronicle\scripts\run.ps1
#   .\wechat-group-chronicle\scripts\run.ps1 2026-11
#   .\wechat-group-chronicle\scripts\run.ps1 2025-07 2026-11
#   .\wechat-group-chronicle\scripts\run.ps1 --config my.json
#
# 如果 PowerShell 拦脚本执行，先执行一次：
#   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

param([Parameter(ValueFromRemainingArguments = $true)]$Rest)

$ErrorActionPreference = "Stop"

# 中文输出必须显式设 UTF-8，否则 PowerShell 默认 GBK，中文列名会乱码
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = if ($env:PYTHON) { $env:PYTHON } else { "python" }

Write-Host "==================== 1/2  分析（五层剖面） ===================="
& $py "$here\profile_month.py" @Rest
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] 分析失败，后面的渲染不会跑" -ForegroundColor Red
    exit 3
}

Write-Host ""
Write-Host "==================== 2/2  渲染（月志 + 合订本） ===================="
& $py "$here\build_chronicle.py" @Rest
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] 渲染失败" -ForegroundColor Red
    exit 3
}

Write-Host ""
Write-Host "完成。打开合订本："
Write-Host "  start output\chronicle\月志-合订.html"
