# Khôi phục bản chạy trước đó (chỉ đổi con trỏ current.txt; không xoá bản nào).
param([string]$InstallRoot, [string]$ToRelease)
. (Join-Path $PSScriptRoot 'common.ps1')
$root = Get-LabRoot $InstallRoot
if (-not $ToRelease) {
    $prev = Join-Path $root 'previous.txt'
    if (-not (Test-Path $prev)) { throw 'Không có bản trước để khôi phục' }
    $ToRelease = (Get-Content $prev -Raw).Trim()
}
Get-ReleasePython $root $ToRelease | Out-Null   # bản đích phải còn nguyên
$from = Get-CurrentRelease $root
Set-CurrentRelease $root $ToRelease
Write-LabLog $root 'ROLLBACK' @{ from = $from; to = $ToRelease }
