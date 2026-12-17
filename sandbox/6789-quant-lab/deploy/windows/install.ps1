# Cài đặt lần đầu hoặc cài một bản mới từ thư mục mã đã có trên máy SBT.
# Ví dụ: powershell -ExecutionPolicy Bypass -File install.ps1 -SourceDir C:\CFP\CFP.plus\sandbox\6789-quant-lab
param(
    [Parameter(Mandatory = $true)][string]$SourceDir,
    [string]$InstallRoot,
    [string]$Release
)
. (Join-Path $PSScriptRoot 'common.ps1')
$root = Get-LabRoot $InstallRoot
$SourceDir = (Resolve-Path $SourceDir).Path
if (-not (Test-Path (Join-Path $SourceDir 'cfpq\core.py'))) { throw "SourceDir không chứa gói cfpq: $SourceDir" }

if (-not $Release) {
    $sha = $null
    if (Get-Command git -ErrorAction SilentlyContinue) { $sha = (& git -C $SourceDir rev-parse --short=12 HEAD 2>$null) }
    $Release = if ($sha) { $sha.Trim() } else { 'local-' + (Get-Stamp) }
}
$relDir = Join-Path $root "releases\$Release"
if (Test-Path $relDir) { throw "Bản $Release đã tồn tại — không ghi đè (dùng upgrade.ps1 hoặc tên bản khác)." }

# 1) Kiểm toàn vẹn mã nguồn theo SHA256SUMS trước khi sao chép
$sums = Join-Path $SourceDir 'SHA256SUMS'
if (Test-Path $sums) {
    $bad = @()
    foreach ($line in Get-Content $sums) {
        if ($line -match '^([0-9a-f]{64})\s+\*?(.+)$') {
            $f = Join-Path $SourceDir ($Matches[2] -replace '/', '\')
            if (-not (Test-Path $f) -or (Get-FileHash -Algorithm SHA256 $f).Hash.ToLower() -ne $Matches[1]) { $bad += $Matches[2] }
        }
    }
    if ($bad.Count -gt 0) { throw ("SHA256 không khớp: " + ($bad -join ', ')) }
    Write-LabLog $root 'SOURCE_VERIFIED' @{ release = $Release; files = (Get-Content $sums).Count }
} else {
    Write-LabLog $root 'SOURCE_NOT_VERIFIED' @{ release = $Release; reason = 'không có SHA256SUMS' }
}

# 2) Sao chép mã vào bản phát hành riêng (không chạm bản đang chạy)
New-Item -ItemType Directory -Force -Path $relDir | Out-Null
Copy-Item -Recurse -Path $SourceDir -Destination (Join-Path $relDir 'src')

# 3) Môi trường Python riêng cho bản này, cài phiên bản đã khoá (miễn phí, từ PyPI)
$pyCmd = Find-Python
$pyArgs = @($pyCmd | Select-Object -Skip 1) + @('-m', 'venv', (Join-Path $relDir 'venv'))
& $pyCmd[0] @pyArgs
$py = Get-ReleasePython $root $Release
& $py -m pip install --disable-pip-version-check -q -r (Join-Path $PSScriptRoot 'requirements-lock.txt')
if ($LASTEXITCODE -ne 0) { throw 'pip install thất bại' }

# 4) Kiểm thử + Evidence; chỉ kích hoạt khi PASS
if (Invoke-LabTests $root $Release) {
    Set-CurrentRelease $root $Release
    Write-LabLog $root 'INSTALLED_ACTIVE' @{ release = $Release }
} else {
    Write-LabLog $root 'INSTALLED_NOT_ACTIVATED' @{ release = $Release; reason = 'kiểm thử FAIL — giữ nguyên bản cũ' }
    exit 1
}
