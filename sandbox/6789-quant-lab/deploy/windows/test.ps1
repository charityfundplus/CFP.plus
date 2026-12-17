# Chạy lại toàn bộ kiểm thử và tạo Evidence cho bản đang chạy (hoặc bản chỉ định).
param([string]$InstallRoot, [string]$Release)
. (Join-Path $PSScriptRoot 'common.ps1')
$root = Get-LabRoot $InstallRoot
if (-not $Release) { $Release = Get-CurrentRelease $root }
if (-not $Release) { throw 'Chưa cài bản nào (chạy install.ps1 trước)' }
if (-not (Invoke-LabTests $root $Release)) { exit 1 }
