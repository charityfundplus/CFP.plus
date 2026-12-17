# Khôi phục từ bản sao lưu: kiểm SHA256, giải nén vào thư mục MỚI (không ghi đè dữ liệu hiện có).
param([Parameter(Mandatory = $true)][string]$BackupZip, [string]$InstallRoot)
. (Join-Path $PSScriptRoot 'common.ps1')
$root = Get-LabRoot $InstallRoot
$expected = ((Get-Content ($BackupZip + '.sha256') -Raw).Trim() -split '\s+')[0]
$actual = (Get-FileHash -Algorithm SHA256 $BackupZip).Hash.ToLower()
if ($expected -ne $actual) { throw "SHA256 không khớp — từ chối khôi phục ($actual ≠ $expected)" }
$dest = Join-Path $root ("restore\restored-" + (Get-Stamp))
Expand-Archive -Path $BackupZip -DestinationPath $dest
Write-LabLog $root 'RESTORE_EXTRACTED' @{ from = $BackupZip; to = $dest; sha256 = $actual
    note = 'Dữ liệu khôi phục nằm ở thư mục mới. Đổi bản chạy bằng rollback.ps1 -ToRelease <bản> nếu cần.' }
