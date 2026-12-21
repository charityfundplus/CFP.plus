# CFP+ 6776 • Gói cài Lenovo MỘT LỆNH (Observe) • 21/12/2026 • SANDBOX
# Anh chạy một lần: kiểm điều kiện → in kế hoạch → hỏi xác nhận MỘT lần → cài → chạy giám sát một lượt → nghiệm thu khô
# một luồng → báo cáo bằng phần mềm → gom Evidence vào một thư mục. Worker đăng ký nhưng TẮT; không token; không SI AI.
# Không gỡ, không ghi đè tác vụ hay cấu hình đã có; không khởi động lại máy; không dừng tiến trình nào.
# Bước 0 kiểm SHA256 mọi tệp của gói theo SHA256SUMS; -SumsSha256 ghim băm của chính SHA256SUMS (lệnh một dòng truyền vào).
# Sai hoặc thiếu tệp nào thì dừng trước khi in kế hoạch, không đổi gì. Băm tính sau khi đổi CRLF về LF (git trên Windows).
param([string]$SupervisorDir, [string]$BackendPath, [string]$Python = "python", [string]$EvidenceRoot, [string]$RepoRoot,
      [string]$SumsSha256)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$repo = if ($RepoRoot) { (Resolve-Path $RepoRoot).Path } else { (Resolve-Path (Join-Path $here "../../..")).Path }
$v2 = Join-Path $repo "sandbox/temporal-sbt-v2"
$local = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $HOME ".local" }
if (-not $EvidenceRoot) { $EvidenceRoot = Join-Path $local "CFP-HUB69/giao-lenovo-evidence" }
$ev = [ordered]@{ schema = "cfp-cai-dat-mot-lenh-6776/1"; t_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    buoc = [ordered]@{}; worker_bat = $false; token = $false; si_ai = $false }
function An([string]$s) {
    if (-not $s) { return $s }
    foreach ($p in @(@($env:LOCALAPPDATA, "%LOCALAPPDATA%"), @($env:APPDATA, "%APPDATA%"), @($env:USERPROFILE, "%USERPROFILE%"), @($HOME, "%USERPROFILE%"))) {
        if ($p[0]) { $s = $s.Replace($p[0].Replace('\', '\\'), $p[1]).Replace($p[0].Replace('\', '/'), $p[1]).Replace($p[0], $p[1]) } }   # cả dạng JSON (87783, 0018)
    foreach ($t in @($env:USERNAME, $env:COMPUTERNAME, $env:USERDOMAIN)) { if ($t -and $t.Length -ge 2) { $s = $s -ireplace [regex]::Escape($t), "<an>" } }
    return $s
}
function Py([string[]]$a, [hashtable]$envs) {
    $envs = @{ PYTHONDONTWRITEBYTECODE = "1" } + $envs   # không ghi __pycache__ vào mã nguồn
    $old = @{}; foreach ($k in $envs.Keys) { $old[$k] = [Environment]::GetEnvironmentVariable($k); [Environment]::SetEnvironmentVariable($k, $envs[$k]) }
    try { $o = (& $Python @a 2>&1 | Out-String); return @{ ma = $LASTEXITCODE; ra = $o } }
    finally { foreach ($k in $envs.Keys) { [Environment]::SetEnvironmentVariable($k, $old[$k]) } }
}
$dir = Join-Path $EvidenceRoot ((Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss-fff") + "-mot-lenh/cong-khai")
New-Item -ItemType Directory -Force -Path $dir | Out-Null

function Bam([string]$p) {   # SHA256 sau khi đổi CRLF → LF, để bản git checkout trên Windows vẫn khớp
    $e = [Text.Encoding]::GetEncoding(28591)
    $t = $e.GetString([IO.File]::ReadAllBytes($p)).Replace("`r`n", "`n")
    $h = [Security.Cryptography.SHA256]::Create()
    return -join ($h.ComputeHash($e.GetBytes($t)) | ForEach-Object { $_.ToString("x2") })
}
function Dung([int]$ma, [string]$msg) {
    Write-Host $msg; (An ($ev | ConvertTo-Json -Depth 6)) | Set-Content (Join-Path $dir "tong-ket.json") -Encoding UTF8; exit $ma
}

# 0. Kiểm SHA256 của gói trước khi làm bất cứ việc gì
$sums = Join-Path $v2 "SHA256SUMS"
$kg = [ordered]@{ ghim = [bool]$SumsSha256; ok = $false; sai = @(); thieu = @() }
$ev.buoc.kiem_goi = $kg
if (-not (Test-Path $sums)) { Dung 4 "Thiếu SHA256SUMS của gói. Dừng, chưa thay đổi gì." }
$kg.sums_sha256 = Bam $sums
if ($SumsSha256 -and ($kg.sums_sha256 -ne $SumsSha256.Trim().ToLower())) {
    Dung 4 "SHA256SUMS không khớp băm ghim trong lệnh. Dừng, chưa thay đổi gì." }
$n = 0
foreach ($dong in Get-Content $sums) {
    if ($dong -notmatch '^([0-9a-f]{64})\s+\*?(.+)$') { continue }
    $f = Join-Path $v2 ($Matches[2].Trim() -replace '^\./', ''); $n++
    if (-not (Test-Path $f)) { $kg.thieu += $Matches[2].Trim() } elseif ((Bam $f) -ne $Matches[1]) { $kg.sai += $Matches[2].Trim() }
}
$kg.so_tep = $n
$kg.ok = ($n -gt 0 -and $kg.sai.Count -eq 0 -and $kg.thieu.Count -eq 0)
if (-not $kg.ok) { Dung 4 ("Gói không khớp SHA256 (sai: {0}; thiếu: {1}). Dừng, chưa thay đổi gì." -f ($kg.sai -join ", "), ($kg.thieu -join ", ")) }
Write-Host ("Gói khớp SHA256: {0} tệp{1}" -f $n, $(if ($SumsSha256) { ", SHA256SUMS đúng băm ghim" } else { "" }))

# 1. Điều kiện
$pv = try { (& $Python --version 2>&1 | Out-String).Trim() } catch { "" }
$ok = $pv -match "Python 3\.(1[0-9]|[2-9][0-9])"
$ev.buoc.dieu_kien = [ordered]@{ ok = $ok; python = $pv; ma_nguon = (Test-Path (Join-Path $v2 "giam_sat.py")) }
if (-not $ok) { Write-Host "Cần Python 3.10 trở lên (lệnh: $Python)."; $ev | ConvertTo-Json -Depth 6 | Set-Content (Join-Path $dir "tong-ket.json") -Encoding UTF8; exit 2 }

# 1b. Thư mục Supervisor đang chạy: lấy từ tác vụ CFP-Supervisor đã có (chỉ đọc), để anh không phải gõ đường dẫn
if (-not $SupervisorDir) {
    $ts = @(Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -eq "CFP-Supervisor" })
    foreach ($a in @($ts | ForEach-Object { $_.Actions })) {
        if ([string]$a.Arguments -match '-File\s+"?([^"]*supervisor\.ps1)') { $SupervisorDir = Split-Path $Matches[1]; break } }
}
$ev.buoc.supervisor = if ($SupervisorDir) { An $SupervisorDir } else { "mac_dinh_trong_kho" }

# 2. Kế hoạch (chưa đổi gì)
$cai = Join-Path $here "cai-dat-lenovo.ps1"
$common = @{ RepoRoot = $repo; Python = $Python; EvidenceRoot = (Join-Path $dir "..\cai-dat") }
if ($SupervisorDir) { $common.SupervisorDir = $SupervisorDir }
if ($BackendPath) { $common.BackendPath = $BackendPath }
Write-Host "=== KẾ HOẠCH (chưa thay đổi gì) ==="
& $cai @common
$ev.buoc.ke_hoach = "da_in"

# 3. Xác nhận MỘT lần
$tl = Read-Host "Gõ CO để cài theo kế hoạch trên (giám sát bật, Worker TẮT), phím khác để dừng"
if ($tl -ne "CO") {
    $ev.buoc.xac_nhan = "khong"; $ev | ConvertTo-Json -Depth 6 | Set-Content (Join-Path $dir "tong-ket.json") -Encoding UTF8
    Write-Host "Đã dừng, chưa thay đổi gì. Evidence: $dir"; exit 0
}
$ev.buoc.xac_nhan = "co"

# 4. Cài
& $cai @common -Apply
$ev.buoc.cai = "xong"

# 5. Giám sát một lượt (dùng cấu hình bộ cài ghi; có bản .moi thì dùng bản anh đang có)
$cfgP = Join-Path $here "lenovo-giam-sat.json"
$c = Get-Content $cfgP -Raw | ConvertFrom-Json
$gsDir = Join-Path $dir "giam-sat"
$envs = @{ CFP_LENOVO_STATE_DIR = $c.CFP_LENOVO_STATE_DIR; CFP_BACKEND_PATH = $c.CFP_BACKEND_PATH; CFP_GIAM_SAT_DIR = $gsDir }
$g = Py @((Join-Path $v2 "giam_sat.py"), "--mot-lan") $envs
$g.ra | Set-Content (Join-Path $dir "giam-sat-mot-luot.json") -Encoding UTF8
$ev.buoc.giam_sat = [ordered]@{ ma = $g.ma }

# 6. Nghiệm thu khô một luồng (Backend của bản vừa tải; không token, không mạng)
$n = Py @((Join-Path $v2 "nghiem_thu_mot_luong.py"), (Join-Path $dir "nghiem-thu-kho-mot-luong.json")) @{ CFP_BACKEND_PATH = (Join-Path $repo "sandbox/6789-quant-lab") }
$ev.buoc.nghiem_thu_kho = [ordered]@{ ma = $n.ma; dat = ($n.ma -eq 0) }

# 7. Báo cáo bằng phần mềm
$b = Py @((Join-Path $v2 "bao_cao.py"), $gsDir, "1") @{}
$ev.buoc.bao_cao = [ordered]@{ ma = $b.ma }

# 8. Gom Evidence, che tên máy, tên người dùng, thư mục cá nhân
foreach ($f in Get-ChildItem -Recurse -File (Split-Path $dir)) {
    $t = Get-Content $f.FullName -Raw; if ($null -ne $t) { (An $t) | Set-Content $f.FullName -Encoding UTF8 -NoNewline }
}
$ev.thu_muc = An $dir
(An ($ev | ConvertTo-Json -Depth 6)) | Set-Content (Join-Path $dir "tong-ket.json") -Encoding UTF8
Write-Host "=== XONG ==="
Write-Host ("Giám sát: mã {0} • Nghiệm thu khô: {1} • Báo cáo: mã {2}" -f $g.ma, $(if ($n.ma -eq 0) { "ĐẠT" } else { "KHÔNG ĐẠT" }), $b.ma)
Write-Host "Evidence (gửi 87783): $(Split-Path $dir)"
