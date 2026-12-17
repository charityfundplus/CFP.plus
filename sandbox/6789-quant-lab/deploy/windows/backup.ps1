# Sao lưu Evidence, nhật ký và con trỏ bản chạy thành một tệp zip có SHA256. Không xoá gì.
param([string]$InstallRoot)
. (Join-Path $PSScriptRoot 'common.ps1')
$root = Get-LabRoot $InstallRoot
$zip = Join-Path $root ("backups\backup-" + (Get-Stamp) + '.zip')
$items = @('evidence', 'logs', 'current.txt', 'previous.txt') | ForEach-Object { Join-Path $root $_ } | Where-Object { Test-Path $_ }
Compress-Archive -Path $items -DestinationPath $zip -CompressionLevel Optimal
$hash = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLower()
Set-Content -Path ($zip + '.sha256') -Value ("{0}  {1}" -f $hash, (Split-Path $zip -Leaf)) -Encoding utf8
Write-LabLog $root 'BACKUP' @{ file = $zip; sha256 = $hash }
