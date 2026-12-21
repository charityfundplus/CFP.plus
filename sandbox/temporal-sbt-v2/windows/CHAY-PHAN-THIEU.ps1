# CFP+ 6776 • Chạy PHẦN CÒN THIẾU sau khi đã cài 9426fb8 trên Lenovo • 21/12/2026 • SANDBOX
# KHÔNG cài lại gì, KHÔNG đăng ký hay sửa tác vụ, KHÔNG khởi động hay dừng tiến trình. Chỉ chạy và đọc:
#  1. Nghiệm thu khô một luồng, đối chiếu bốn lỗi, thí điểm khô Team, bằng Python có sẵn trên máy. Backend là mã
#     sandbox/6789-quant-lab của chính worktree (CFP_BACKEND_PATH); từ Lô 12 Gateway 3.0 không cần numpy.
#  2. Render (Backend và Gateway 3.0): thử /api/health tối đa 3 lần, mỗi lần chờ 90 giây (gói free ngủ sau 15 phút).
#  3. Backend Local: cấu hình đã nghiệm thu chỉ có tác vụ CFP6789-Health (mỗi giờ) và CFP6789-Backup, KHÔNG có máy chủ API
#     chạy thường trực; báo trạng thái hai tác vụ, dòng HEALTH gần nhất, cổng 8000 có mở không. Gateway 3.0 chạy trên
#     Render, Lenovo gọi qua https; trên Lenovo không có Gateway riêng.
#  4. Supervisor (chỉ tác vụ chạy supervisor.ps1): trạng thái, kiểu đăng nhập, cửa sổ ẩn, heartbeat; in KẾ HOẠCH chạy nền
#     S4U (không -Apply). Tác vụ pilot Temporal cũ chạy Run.ps1 (CFP505 Temporal Pilot) báo riêng, không coi là Supervisor.
#  5. Worker: tác vụ và tiến trình thật phải TẮT. Token: chỉ báo có hay không.
# Evidence: %LOCALAPPDATA%\CFP-HUB69\giao-lenovo-evidence\<thời gian>-phan-thieu\cong-khai (che tên máy, tên người dùng).
param([string]$Python = "python", [string]$PythonBackend, [string]$EvidenceRoot, [string]$RepoRoot)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$repo = if ($RepoRoot) { (Resolve-Path $RepoRoot).Path } else { (Resolve-Path (Join-Path $here "../../..")).Path }
$v2 = Join-Path $repo "sandbox/temporal-sbt-v2"
$local = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $HOME ".local" }
if (-not $EvidenceRoot) { $EvidenceRoot = Join-Path $local "CFP-HUB69/giao-lenovo-evidence" }
function An([string]$s) {
    if (-not $s) { return $s }
    foreach ($p in @(@($env:LOCALAPPDATA, "%LOCALAPPDATA%"), @($env:APPDATA, "%APPDATA%"), @($env:USERPROFILE, "%USERPROFILE%"), @($HOME, "%USERPROFILE%"))) {
        if ($p[0]) { $s = $s.Replace($p[0].Replace('\', '\\'), $p[1]).Replace($p[0].Replace('\', '/'), $p[1]).Replace($p[0], $p[1]) } }
    foreach ($t in @($env:USERNAME, $env:COMPUTERNAME, $env:USERDOMAIN)) { if ($t -and $t.Length -ge 2) { $s = $s -ireplace [regex]::Escape($t), "<an>" } }
    return $s
}
function Ghi([string]$p, [string]$t) { [IO.File]::WriteAllText($p, $t, (New-Object Text.UTF8Encoding $false)) }
function Doc([string]$p) { return [IO.File]::ReadAllText($p, [Text.Encoding]::UTF8) }
function Py([string]$exe, [string[]]$a, [hashtable]$envs) {
    $envs = @{ PYTHONDONTWRITEBYTECODE = "1"; PYTHONIOENCODING = "utf-8"; PYTHONUTF8 = "1" } + $envs
    $old = @{}; foreach ($k in $envs.Keys) { $old[$k] = [Environment]::GetEnvironmentVariable($k); [Environment]::SetEnvironmentVariable($k, $envs[$k]) }
    $encCu = [Console]::OutputEncoding; $eapCu = $ErrorActionPreference
    try {
        try { [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false } catch { }
        $ErrorActionPreference = "Continue"
        $o = (& $exe @a 2>&1 | ForEach-Object { "$_" } | Out-String); return @{ ma = $LASTEXITCODE; ra = $o }
    }
    finally {
        $ErrorActionPreference = $eapCu
        try { [Console]::OutputEncoding = $encCu } catch { }
        foreach ($k in $envs.Keys) { [Environment]::SetEnvironmentVariable($k, $old[$k]) }
    }
}
function Tac([string]$ten) {
    $t = Get-ScheduledTask -TaskName $ten -ErrorAction SilentlyContinue
    if (-not $t) { return [ordered]@{ co = $false } }
    $i = $t | Get-ScheduledTaskInfo -ErrorAction SilentlyContinue
    return [ordered]@{ co = $true; trang_thai = [string]$t.State; bat = [bool]$t.Settings.Enabled
        kieu_dang_nhap = [string]$t.Principal.LogonType; lan_chay_cuoi = $(if ($i) { [string]$i.LastRunTime } else { "" })
        ket_qua_cuoi = $(if ($i) { [string]$i.LastTaskResult } else { "" }) }
}
function Cong([int]$n) { $tc = New-Object Net.Sockets.TcpClient; $r = $false; try { $r = $tc.ConnectAsync("127.0.0.1", $n).Wait(2000) } catch { }; $tc.Close(); return $r }

$dir = Join-Path $EvidenceRoot ((Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss-fff") + "-phan-thieu/cong-khai")
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$ev = [ordered]@{ schema = "cfp-phan-thieu-6776/1"; t_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    cai_lai = $false; sua_tac_vu = $false; worker_bat = $false; buoc = [ordered]@{} }

# 1. Nghiệm thu khô, đối chiếu bốn lỗi, thí điểm khô Team
# Lenovo 21/12 04:25Z: không có bản Backend 6789 cài sẵn (%LOCALAPPDATA%\CFP\6789-quant-lab không có). Không đi tìm Python
# Backend nữa: dùng Python có sẵn; Backend là mã của worktree (Lô 12 không cần numpy, config.py không cần PyYAML).
if (-not $PythonBackend) { $PythonBackend = $Python }
$ev.buoc.python_backend = An $PythonBackend
$bk = @{ CFP_BACKEND_PATH = (Join-Path $repo "sandbox/6789-quant-lab") }
Write-Host "[1] Nghiệm thu khô bằng $(An $PythonBackend)"
$n = Py $PythonBackend @((Join-Path $v2 "nghiem_thu_mot_luong.py"), (Join-Path $dir "nghiem-thu-kho-mot-luong.json")) $bk
Ghi (Join-Path $dir "nghiem-thu-kho.log") $n.ra
$dc = Py $PythonBackend @((Join-Path $v2 "doi_chieu_bon_loi.py"), (Join-Path $dir "doi-chieu-bon-loi.json")) $bk
Ghi (Join-Path $dir "doi-chieu-bon-loi.log") $dc.ra
$td = Py $PythonBackend @((Join-Path $v2 "thi_diem_team.py"), (Join-Path $dir "thi-diem-team")) $bk
Ghi (Join-Path $dir "thi-diem-team.log") $td.ra
$tdj = Join-Path $dir "thi-diem-team/thi-diem-team.json"
$ev.buoc.nghiem_thu_kho = [ordered]@{ ma = $n.ma; dat = ($n.ma -eq 0) }
$ev.buoc.doi_chieu_bon_loi = [ordered]@{ ma = $dc.ma; dat = ($dc.ma -eq 0) }
$ev.buoc.thi_diem_team = [ordered]@{ ma = $td.ma; dat = ($td.ma -eq 0)
    activity_that = ((Test-Path $tdj) -and ((Doc $tdj) -match '"activity": "that"')) }

# 2. Render: thử lại, chờ lâu (đánh thức gói free không tính là lỗi Backend)
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$lan = @()
foreach ($k in 1..3) {
    $t0 = Get-Date
    try {
        $r = Invoke-RestMethod "https://cfp-forum-office-sandbox-p0.onrender.com/api/health" -TimeoutSec 90
        $lan += [ordered]@{ lan = $k; ok = $true; giay = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1); build = [string]$r.build }; break
    } catch { $lan += [ordered]@{ lan = $k; ok = $false; giay = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1); loi = $_.Exception.Message } }
}
$ev.buoc.render = [ordered]@{ lan_thu = $lan; ok = [bool]($lan | Where-Object { $_.ok }) }
Write-Host ("[2] Render: {0}" -f $(if ($ev.buoc.render.ok) { "trả lời sau $($lan[-1].giay) giây, build $($lan[-1].build)" } else { "không trả lời sau $($lan.Count) lần" }))

# 3. Backend Local (cấu hình đã nghiệm thu: tác vụ theo giờ, không có máy chủ API thường trực)
$lab = Join-Path $local "CFP\6789-quant-lab"
$hl = ""
$lg = @(Get-ChildItem (Join-Path $lab "logs") -Filter "lab-*.jsonl" -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1)
if ($lg.Count) { $hl = @((Doc $lg[0].FullName) -split "`n" | Where-Object { $_ -match '"HEALTH"' } | Select-Object -Last 1)[0] }
$ev.buoc.backend_local = [ordered]@{ thu_muc_co = (Test-Path $lab); ban = $(if (Test-Path (Join-Path $lab "current.txt")) { (Doc (Join-Path $lab "current.txt")).Trim() } else { "" })
    cfp6789_health = (Tac "CFP6789-Health"); cfp6789_backup = (Tac "CFP6789-Backup"); cong_8000 = (Cong 8000)
    health_gan_nhat = [string]$hl
    backend_worktree = (An $bk.CFP_BACKEND_PATH)
    ghi_chu = $(if (Test-Path $lab) { "Cấu hình đã nghiệm thu không có máy chủ API thường trực; cổng 8000 đóng là bình thường. Gateway 3.0 chạy trên Render." }
        else { "Máy này không có bản Backend 6789 cài sẵn; nghiệm thu dùng mã Backend của worktree. Gateway 3.0 chạy trên Render; Backend Local thường trực là đề xuất riêng, chờ anh quyết." }) }
Write-Host ("[3] Backend Local: bản {0}, CFP6789-Health {1}, cổng 8000 {2}" -f $ev.buoc.backend_local.ban, $ev.buoc.backend_local.cfp6789_health.trang_thai, $ev.buoc.backend_local.cong_8000)

# 4. Temporal, Supervisor (tìm trên MỌI thư mục của Task Scheduler, theo tên và theo lệnh chạy), giám sát một lượt
# Lenovo 21/12 04:09Z: không có tác vụ tên CFP-Supervisor, heartbeat FileNotFoundError. Chỉ đọc, không đăng ký gì.
$ds = @(Get-ScheduledTask -ErrorAction SilentlyContinue)
$lenhTac = { param($t) (@($t.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -join " | ") }
$cfp = @($ds | Where-Object { $_.TaskName -like "CFP*" -or $_.TaskName -like "*Supervisor*" -or ((& $lenhTac $_) -match 'supervisor\.ps1|windows-supervisor|\\Run\.ps1') })
$ev.buoc.tac_vu_cfp = @($cfp | ForEach-Object { [ordered]@{ ten = $_.TaskName; thu_muc = [string]$_.TaskPath; trang_thai = [string]$_.State
    kieu_dang_nhap = [string]$_.Principal.LogonType; lenh = (An (& $lenhTac $_)) } })
# Lenovo 21/12 04:31Z: mẫu \Run.ps1 nhận nhầm "CFP505 Temporal Pilot" (Pilot505\Run.ps1) là Supervisor. Supervisor chỉ là tác vụ chạy
# supervisor.ps1; tác vụ chạy Run.ps1 là pilot Temporal cũ, báo riêng (register-supervisor a95fa9e cũng không đụng nó).
$supT = @($cfp | Where-Object { (& $lenhTac $_) -match 'supervisor\.ps1' } | Sort-Object { $_.TaskName -ne "CFP-Supervisor" })
$pilot = @($cfp | Where-Object { ((& $lenhTac $_) -match '\\Run\.ps1') -and -not ((& $lenhTac $_) -match 'supervisor\.ps1') })
$ev.buoc.temporal_pilot = @($pilot | ForEach-Object { $x = Tac $_.TaskName; $x.ten = $_.TaskName; $x.lenh = (An (& $lenhTac $_))
    $x.ghi_chu = "Tác vụ pilot Temporal cũ, không phải Supervisor. Chỉ đọc, không sửa."; $x })
$sd = $null; $arg = ""
if ($supT.Count) { $arg = & $lenhTac $supT[0]; if ($arg -match '-File\s+"?([^"]*\.ps1)') { $sd = Split-Path $Matches[1] } }
$supP = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match 'supervisor\.ps1|windows-supervisor' })
# heartbeat: theo thư mục của tác vụ Supervisor; không có thì tìm tệp supervisor-heartbeat.json trong %LOCALAPPDATA%\CFP-HUB69
$hbTep = @()
if ($sd) {
    $sdir = Join-Path $sd "state"; $sj = Join-Path $sd "supervisor.json"
    if (Test-Path $sj) { try { $sx = Doc $sj | ConvertFrom-Json; if ($sx.state_dir) { $sdir = $sx.state_dir } } catch { } }
    if (Test-Path (Join-Path $sdir "supervisor-heartbeat.json")) { $hbTep += Get-Item (Join-Path $sdir "supervisor-heartbeat.json") }
}
if (-not $hbTep.Count) { $hbTep = @(Get-ChildItem -Recurse -File (Join-Path $local "CFP-HUB69") -Filter "supervisor-heartbeat.json" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending) }
$hb = if ($hbTep.Count) { [math]::Round(((Get-Date) - $hbTep[0].LastWriteTime).TotalSeconds) } else { $null }
$ev.buoc.temporal = [ordered]@{ tien_trinh = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like "temporal*" }).Count; cong_7233 = (Cong 7233) }
$ev.buoc.supervisor = [ordered]@{ tac_vu_ten = $(if ($supT.Count) { $supT[0].TaskName } else { "" }); tac_vu = $(if ($supT.Count) { Tac $supT[0].TaskName } else { [ordered]@{ co = $false } })
    tien_trinh = $supP.Count; cua_so_an = [bool]($arg -match 'WindowStyle\s+Hidden'); heartbeat_tep = @($hbTep | ForEach-Object { An $_.FullName })
    heartbeat_giay = $hb; chay_nen_khi_chua_dang_nhap = ($supT.Count -gt 0 -and [string]$supT[0].Principal.LogonType -eq "S4U") }
$ev.buoc.giam_sat = Tac "CFP-HUB69-GiamSat"
# Giám sát một lượt với đường dẫn đúng: heartbeat tìm được, Backend 6789 đang cài (releases\<bản>\src) để so với Render
$labSrc = ""; if ($ev.buoc.backend_local.ban) { $labSrc = Join-Path $lab ("releases\" + $ev.buoc.backend_local.ban + "\src") }
$gsEnv = @{ CFP_GIAM_SAT_DIR = (Join-Path $dir "giam-sat"); CFP_LENOVO_STATE_DIR = $(if ($hbTep.Count) { Split-Path $hbTep[0].FullName } else { "" })
    CFP_BACKEND_PATH = $(if ($labSrc -and (Test-Path $labSrc)) { $labSrc } else { $bk.CFP_BACKEND_PATH }) }
$g = Py $Python @((Join-Path $v2 "giam_sat.py"), "--mot-lan") $gsEnv
Ghi (Join-Path $dir "giam-sat-mot-luot.json") $g.ra
$ev.buoc.giam_sat_mot_luot = [ordered]@{ ma = $g.ma; heartbeat_dir_dat = [bool]$gsEnv.CFP_LENOVO_STATE_DIR; backend_src_dat = [bool]$gsEnv.CFP_BACKEND_PATH
    backend_src_nguon = $(if ($gsEnv.CFP_BACKEND_PATH -eq $bk.CFP_BACKEND_PATH) { "worktree" } else { "ban_cai" }) }
if ($sd -and (Test-Path (Join-Path $sd "register-supervisor.ps1")) -and -not $ev.buoc.supervisor.chay_nen_khi_chua_dang_nhap) {
    $kh = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $sd "register-supervisor.ps1") -Logon S4U -Mode Observe -KhongTuChayLai 2>&1 | Out-String
    Ghi (Join-Path $dir "ke-hoach-supervisor-s4u.txt") $kh
    $ev.buoc.supervisor.ke_hoach_s4u = "đã in kế hoạch, chưa đăng ký (cần anh duyệt, chạy với quyền quản trị)"
} elseif (-not $supT.Count) {
    $ev.buoc.supervisor.ke_hoach_s4u = "không thấy tác vụ Supervisor nào; bước đăng ký a95fa9e (register-supervisor.ps1) vẫn chờ anh chạy"
}
Write-Host ("[4] Temporal 7233 {0}; Supervisor: tác vụ '{1}' {2}, tiến trình {3}, heartbeat {4}" -f $ev.buoc.temporal.cong_7233, $ev.buoc.supervisor.tac_vu_ten,
    $ev.buoc.supervisor.tac_vu.trang_thai, $supP.Count, $(if ($null -ne $hb) { "$hb giây" } else { "không thấy tệp" }))
Write-Host ("    Tác vụ CFP trên máy: {0}" -f (@($cfp | ForEach-Object { "$($_.TaskPath)$($_.TaskName)=$($_.State)" }) -join ", "))

# 5. Worker phải TẮT (tác vụ và tiến trình thật); token chỉ báo có hay không
$wt = Get-ScheduledTask -TaskName "CFP-HUB69-Worker" -ErrorAction SilentlyContinue
$wp = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match 'temporal-sbt-v2\\(worker|chay_luong_that)\.py' })
$tok = @("CFP_GW3_TOKEN", "CFPQ_HG_TOKEN", "CFPQ_API_TOKEN" | ForEach-Object { $nm = $_; foreach ($sc in "Process", "User", "Machine") { if ([Environment]::GetEnvironmentVariable($nm, $sc)) { "$nm ($sc)" } } })
$ev.buoc.worker = [ordered]@{ tac_vu = (Tac "CFP-HUB69-Worker"); tien_trinh = $wp.Count
    tat = ((-not $wt -or -not $wt.Settings.Enabled) -and $wp.Count -eq 0); token_co = ($tok.Count -gt 0); token_ten = ($tok -join ", ") }
Write-Host ("[5] Worker tắt: {0} (tiến trình {1}); token trong biến môi trường: {2}" -f $ev.buoc.worker.tat, $wp.Count, $ev.buoc.worker.token_co)

# 6. Tổng kết, che tên, in đường dẫn
$ev.dat = ($ev.buoc.nghiem_thu_kho.dat -and $ev.buoc.doi_chieu_bon_loi.dat -and $ev.buoc.thi_diem_team.dat -and $ev.buoc.worker.tat)
foreach ($f in Get-ChildItem -Recurse -File (Split-Path $dir)) { $t = Doc $f.FullName; if ($t) { Ghi $f.FullName (An $t) } }
Ghi (Join-Path $dir "tong-ket.json") (An ($ev | ConvertTo-Json -Depth 6))
$dd = { param($x) if ($x) { "ĐẠT" } else { "KHÔNG ĐẠT" } }
Write-Host ("=== Nghiệm thu khô: {0} • Bốn lỗi: {1} • Thí điểm Team: {2} • Worker tắt: {3} ===" -f (& $dd $ev.buoc.nghiem_thu_kho.dat),
    (& $dd $ev.buoc.doi_chieu_bon_loi.dat), (& $dd $ev.buoc.thi_diem_team.dat), $ev.buoc.worker.tat)
Write-Host "Evidence (gửi 87783): $(Split-Path $dir)"
exit $(if ($ev.dat) { 0 } else { 1 })
