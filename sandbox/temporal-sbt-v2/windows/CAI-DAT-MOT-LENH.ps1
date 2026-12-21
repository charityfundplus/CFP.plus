# CFP+ 6776 • Gói cài Lenovo MỘT LỆNH (Observe) • 21/12/2026 • SANDBOX
# Anh chạy một lần: kiểm điều kiện → in kế hoạch → hỏi xác nhận MỘT lần → cài → chạy giám sát một lượt → nghiệm thu khô
# một luồng → báo cáo bằng phần mềm → gom Evidence vào một thư mục. Worker đăng ký nhưng TẮT; không token; không SI AI.
# Không gỡ, không ghi đè tác vụ hay cấu hình đã có; không khởi động lại máy; không dừng tiến trình nào.
# Bước 0 kiểm SHA256 mọi tệp của gói theo SHA256SUMS; -SumsSha256 ghim băm của chính SHA256SUMS (lệnh một dòng truyền vào).
# Sai hoặc thiếu tệp nào thì dừng trước khi in kế hoạch, không đổi gì. Băm tính sau khi đổi CRLF về LF (git trên Windows).
# -PythonBackend: Python có thư viện của Backend (numpy...) cho nghiệm thu khô; mặc định tự tìm môi trường Python của bản
# Backend 6789 đang chạy trên máy (%LOCALAPPDATA%\CFP\6789-quant-lab\releases\<bản>\venv), không cài thêm gì.
param([string]$SupervisorDir, [string]$BackendPath, [string]$Python = "python", [string]$EvidenceRoot, [string]$RepoRoot,
      [string]$SumsSha256, [string]$PythonBackend)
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
# Windows PowerShell 5.1 (0018 bản 3): tệp .ps1 lưu UTF-8 CÓ BOM; đọc tệp luôn -Encoding UTF8; ghi tệp UTF-8 không BOM
# (Python đọc được); Python in ra UTF-8 và PowerShell nhận đúng UTF-8; lỗi in ra stderr của Python không làm dừng bộ cài.
function Ghi([string]$p, [string]$t) { [IO.File]::WriteAllText($p, $t, (New-Object Text.UTF8Encoding $false)) }
function Doc([string]$p) { return [IO.File]::ReadAllText($p, [Text.Encoding]::UTF8) }   # bỏ BOM nếu có
function Py([string[]]$a, [hashtable]$envs, [string]$exe) {
    if (-not $exe) { $exe = $Python }
    # không ghi __pycache__ vào mã nguồn; vào ra UTF-8 kể cả khi đầu ra bị chuyển hướng (Windows mặc định cp1252)
    $envs = @{ PYTHONDONTWRITEBYTECODE = "1"; PYTHONIOENCODING = "utf-8"; PYTHONUTF8 = "1" } + $envs
    $old = @{}; foreach ($k in $envs.Keys) { $old[$k] = [Environment]::GetEnvironmentVariable($k); [Environment]::SetEnvironmentVariable($k, $envs[$k]) }
    $encCu = [Console]::OutputEncoding; $eapCu = $ErrorActionPreference
    try {
        try { [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false } catch { }
        $ErrorActionPreference = "Continue"   # PS 5.1: dòng stderr của chương trình ngoài + "Stop" sẽ dừng cả bộ cài
        $o = (& $exe @a 2>&1 | ForEach-Object { "$_" } | Out-String); return @{ ma = $LASTEXITCODE; ra = $o }
    }
    finally {
        $ErrorActionPreference = $eapCu
        try { [Console]::OutputEncoding = $encCu } catch { }
        foreach ($k in $envs.Keys) { [Environment]::SetEnvironmentVariable($k, $old[$k]) }
    }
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
    Write-Host $msg; Ghi (Join-Path $dir "tong-ket.json") (An ($ev | ConvertTo-Json -Depth 6)); exit $ma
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
foreach ($dong in Get-Content $sums -Encoding UTF8) {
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
if (-not $ok) { Write-Host "Cần Python 3.10 trở lên (lệnh: $Python)."; Ghi (Join-Path $dir "tong-ket.json") (An ($ev | ConvertTo-Json -Depth 6)); exit 2 }

# 1a. Python của Backend cho nghiệm thu khô (cần numpy của Backend; Lenovo 21/12 04:02Z: Python hệ thống thiếu thư viện)
if (-not $PythonBackend) {
    $lab = Join-Path $local "CFP\6789-quant-lab"; $cur = Join-Path $lab "current.txt"
    if (Test-Path $cur) { $rel = (Doc $cur).Trim(); $cand = Join-Path $lab "releases\$rel\venv\Scripts\python.exe"; if (Test-Path $cand) { $PythonBackend = $cand } }
}
if (-not $PythonBackend) { $PythonBackend = $Python }
$ev.buoc.python_backend = An $PythonBackend

# 1b. Thư mục Supervisor đang chạy: lấy từ tác vụ CFP-Supervisor đã có (chỉ đọc), để anh không phải gõ đường dẫn
if (-not $SupervisorDir) {
    $ts = @(Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -eq "CFP-Supervisor" })
    foreach ($a in @($ts | ForEach-Object { $_.Actions })) {
        if ([string]$a.Arguments -match '-File\s+"?([^"]*supervisor\.ps1)') { $SupervisorDir = Split-Path $Matches[1]; break } }
}
$ev.buoc.supervisor = if ($SupervisorDir) { An $SupervisorDir } else { "mac_dinh_trong_kho" }

# 2. Kế hoạch (chưa đổi gì)
$cai = Join-Path $here "cai-dat-lenovo.ps1"
$common = @{ RepoRoot = $repo; Python = $Python; EvidenceRoot = (Join-Path $dir "..\cai-dat")
    BanGhiDir = (Join-Path (Split-Path $EvidenceRoot) "cai-dat-ban-ghi") }
if ($SupervisorDir) { $common.SupervisorDir = $SupervisorDir }
if ($BackendPath) { $common.BackendPath = $BackendPath }
Write-Host "=== KẾ HOẠCH (chưa thay đổi gì) ==="
& $cai @common
$ev.buoc.ke_hoach = "da_in"

# 3. Xác nhận MỘT lần
$tl = Read-Host "Gõ CO để cài theo kế hoạch trên (giám sát bật, Worker TẮT), phím khác để dừng"
if ($tl -ne "CO") {
    $ev.buoc.xac_nhan = "khong"; Ghi (Join-Path $dir "tong-ket.json") (An ($ev | ConvertTo-Json -Depth 6))
    Write-Host "Đã dừng, chưa thay đổi gì. Evidence: $dir"; exit 0
}
$ev.buoc.xac_nhan = "co"

# 4. Cài
& $cai @common -Apply
$ev.buoc.cai = "xong"

# 5. Giám sát một lượt (dùng cấu hình bộ cài ghi; có bản .moi thì dùng bản anh đang có)
$cfgP = Join-Path $here "lenovo-giam-sat.json"
$c = Doc $cfgP | ConvertFrom-Json
$gsDir = Join-Path $dir "giam-sat"
$envs = @{ CFP_LENOVO_STATE_DIR = $c.CFP_LENOVO_STATE_DIR; CFP_BACKEND_PATH = $c.CFP_BACKEND_PATH; CFP_GIAM_SAT_DIR = $gsDir }
$g = Py @((Join-Path $v2 "giam_sat.py"), "--mot-lan") $envs
Ghi (Join-Path $dir "giam-sat-mot-luot.json") $g.ra
$ev.buoc.giam_sat = [ordered]@{ ma = $g.ma }

# 6. Nghiệm thu khô một luồng (Backend của bản vừa tải; không token, không mạng)
$n = Py @((Join-Path $v2 "nghiem_thu_mot_luong.py"), (Join-Path $dir "nghiem-thu-kho-mot-luong.json")) @{ CFP_BACKEND_PATH = (Join-Path $repo "sandbox/6789-quant-lab") } $PythonBackend
Ghi (Join-Path $dir "nghiem-thu-kho.log") $n.ra   # lỗi (nếu có) nằm ở đây, để đọc nguyên nhân KHÔNG ĐẠT
$ev.buoc.nghiem_thu_kho = [ordered]@{ ma = $n.ma; dat = ($n.ma -eq 0) }

# 6b. Đối chiếu bốn lỗi Temporal V2 và thí điểm khô một Team SBT trọn vòng (không token, không mạng ngoài, Worker tắt)
$bk = @{ CFP_BACKEND_PATH = (Join-Path $repo "sandbox/6789-quant-lab") }
$dc = Py @((Join-Path $v2 "doi_chieu_bon_loi.py"), (Join-Path $dir "doi-chieu-bon-loi.json")) $bk $PythonBackend
Ghi (Join-Path $dir "doi-chieu-bon-loi.log") $dc.ra
$ev.buoc.doi_chieu_bon_loi = [ordered]@{ ma = $dc.ma; dat = ($dc.ma -eq 0) }
$td = Py @((Join-Path $v2 "thi_diem_team.py"), (Join-Path $dir "thi-diem-team")) $bk $PythonBackend
Ghi (Join-Path $dir "thi-diem-team.log") $td.ra
$ev.buoc.thi_diem_team = [ordered]@{ ma = $td.ma; dat = ($td.ma -eq 0)
    activity_that = ((Test-Path (Join-Path $dir "thi-diem-team/thi-diem-team.json")) -and ((Doc (Join-Path $dir "thi-diem-team/thi-diem-team.json")) -match '"activity": "that"')) }

# 7. Báo cáo bằng phần mềm
$b = Py @((Join-Path $v2 "bao_cao.py"), $gsDir, "1") @{}
$ev.buoc.bao_cao = [ordered]@{ ma = $b.ma }

# 8. Gom Evidence, che tên máy, tên người dùng, thư mục cá nhân
foreach ($f in Get-ChildItem -Recurse -File (Split-Path $dir)) {
    $t = Doc $f.FullName; if ($t) { Ghi $f.FullName (An $t) }
}
$ev.thu_muc = An $dir
Ghi (Join-Path $dir "tong-ket.json") (An ($ev | ConvertTo-Json -Depth 6))
Write-Host "=== XONG ==="
$dd = { param($x) if ($x) { "ĐẠT" } else { "KHÔNG ĐẠT" } }
Write-Host ("Giám sát: mã {0} • Nghiệm thu khô: {1} • Bốn lỗi: {2} • Thí điểm Team: {3} • Báo cáo: mã {4}" -f $g.ma,
    (& $dd ($n.ma -eq 0)), (& $dd ($dc.ma -eq 0)), (& $dd ($td.ma -eq 0)), $b.ma)
Write-Host "Đưa máy về như trước khi cài: powershell -NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $here 'GO-CAI-DAT.ps1')`" (thêm -Apply)"
Write-Host "Evidence (gửi 87783): $(Split-Path $dir)"
