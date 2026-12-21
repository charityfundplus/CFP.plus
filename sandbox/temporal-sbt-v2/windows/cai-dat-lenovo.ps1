# CFP+ 6776 • Bộ cài tự khởi động trên Lenovo (Observe) • 21/12/2026 • SANDBOX
# Mặc định chỉ IN RA kế hoạch, không đổi gì. Thêm -Apply để đăng ký.
# - Dùng lại tác vụ CFP đã có (CFP-Supervisor, CFP6789-Health, CFP6789-Backup, ...): không ghi đè, không gỡ, không tạo trùng.
# - Đăng ký CFP-HUB69-GiamSat (khi đăng nhập): chạy giam_sat.py liên tục, Observe, không tự chạy lại khi lỗi.
# - Đăng ký CFP-HUB69-Worker ở trạng thái TẮT (Disabled). Worker chỉ bật khi Human Governance cấp quyền và token.
# - Temporal và Gateway: chỉ kiểm có tự khởi động chưa và báo; không cài thêm dịch vụ (không trùng).
# - Ghi Evidence vào %LOCALAPPDATA%\CFP-HUB69\giao-lenovo-evidence\<thời gian>\cong-khai\cai-dat-6776.json
# - Với -Apply: ghi bản ghi cài đặt (tác vụ và tệp cấu hình do lần này tạo) để GO-CAI-DAT.ps1 đưa máy về trạng thái cũ.
param([string]$RepoRoot, [string]$SupervisorDir, [string]$BackendPath, [string]$Python = "python", [string]$EvidenceRoot,
      [string]$BanGhiDir, [switch]$Apply)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
if (-not $RepoRoot) { $RepoRoot = (Resolve-Path (Join-Path $here "..\..\..")).Path }
$v2 = Join-Path $RepoRoot "sandbox/temporal-sbt-v2"
if (-not $SupervisorDir) { $SupervisorDir = Join-Path $RepoRoot "sandbox/windows-supervisor" }
$local = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $HOME ".local" }
if (-not $EvidenceRoot) { $EvidenceRoot = Join-Path $local "CFP-HUB69/giao-lenovo-evidence" }
$ev = [ordered]@{ schema = "cfp-cai-dat-6776/1"; t_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    apply = [bool]$Apply; worker_bat = $false; token = $false }
# Evidence công khai: không ghi tên máy, tên người dùng Windows; đường dẫn cá nhân thay bằng biến (87783, 0017)
function An([string]$s) {
    if (-not $s) { return $s }
    foreach ($p in @(@($env:LOCALAPPDATA, "%LOCALAPPDATA%"), @($env:APPDATA, "%APPDATA%"), @($env:USERPROFILE, "%USERPROFILE%"), @($HOME, "%USERPROFILE%"))) {
        if ($p[0]) { $s = $s.Replace($p[0].Replace('\', '\\'), $p[1]).Replace($p[0].Replace('\', '/'), $p[1]).Replace($p[0], $p[1]) }   # cả dạng JSON (\\) (87783, 0018)
    }
    foreach ($t in @($env:USERNAME, $env:COMPUTERNAME, $env:USERDOMAIN)) { if ($t -and $t.Length -ge 2) { $s = $s -ireplace [regex]::Escape($t), "<an>" } }
    return $s
}

function Ghi([string]$p, [string]$t) { [IO.File]::WriteAllText($p, $t, (New-Object Text.UTF8Encoding $false)) }   # UTF-8 không BOM

# 1. Python
try { $ev.python = (& $Python --version 2>&1 | Out-String).Trim() } catch { $ev.python = "khong_chay_duoc: $Python" }

# 2. Thư mục heartbeat của Supervisor (đọc supervisor.json, mặc định <SupervisorDir>\state)
$stateDir = Join-Path $SupervisorDir "state"
$cfgPath = Join-Path $SupervisorDir "supervisor.json"
if (Test-Path $cfgPath) { try { $c = [IO.File]::ReadAllText($cfgPath, [Text.Encoding]::UTF8) | ConvertFrom-Json; if ($c.state_dir) { $stateDir = $c.state_dir } } catch { } }
$ev.heartbeat_dir = An $stateDir
$ev.heartbeat_co = Test-Path (Join-Path $stateDir "supervisor-heartbeat.json")

# 3. Tác vụ CFP đã có (dùng lại, không đụng)
$co = @(Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -like "CFP*" })
$ev.tac_vu_da_co = @($co | ForEach-Object { [ordered]@{ ten = $_.TaskName; trang_thai = [string]$_.State } })
$ten = @($co | ForEach-Object { $_.TaskName })

# 4. Temporal/Gateway tự khởi động: chỉ báo
$tp = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like "temporal*" })
$ev.temporal_dang_chay = ($tp.Count -gt 0)
$ev.temporal_tu_khoi_dong = (@($co | Where-Object { ($_.Actions | Out-String) -match "temporal" }).Count -gt 0)
$ev.gateway = "Render Sandbox https://cfp-forum-office-sandbox-p0.onrender.com (Lenovo gọi qua https, không chạy Gateway thứ hai)"

# 5. Kế hoạch
$psExe = (Get-Command powershell.exe -ErrorAction SilentlyContinue).Source
if (-not $psExe) { $psExe = "powershell.exe" }
$giamSat = Join-Path $here "chay-giam-sat.ps1"
$ke = @(
    [ordered]@{ ten = "CFP-HUB69-GiamSat"; bat = $true; lam = "$psExe -NoProfile -ExecutionPolicy Bypass -File `"$giamSat`"" },
    [ordered]@{ ten = "CFP-HUB69-Worker"; bat = $false; lam = "$Python `"$(Join-Path $v2 'worker.py')`"" }
)
$ev.ke_hoach = @()
foreach ($k in $ke) {
    if ($ten -contains $k.ten) { $ev.ke_hoach += [ordered]@{ ten = $k.ten; viec = "bo_qua_da_co" }; continue }
    if (-not $Apply) { $ev.ke_hoach += [ordered]@{ ten = $k.ten; viec = "se_dang_ky"; bat = $k.bat; lam = (An $k.lam) }; continue }
    $exe, $arg = if ($k.ten -eq "CFP-HUB69-GiamSat") { $psExe, "-NoProfile -ExecutionPolicy Bypass -File `"$giamSat`"" } else { $Python, "`"$(Join-Path $v2 'worker.py')`"" }
    $action = New-ScheduledTaskAction -Execute $exe -Argument $arg -WorkingDirectory $v2
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -RestartCount 0 -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Disable:(-not $k.bat)
    $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $k.ten -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
        -Description "CFP+ 6776 SANDBOX Observe" | Out-Null
    $ev.ke_hoach += [ordered]@{ ten = $k.ten; viec = "da_dang_ky"; bat = $k.bat }
}

$taoMoi = @($ev.ke_hoach | Where-Object { $_.viec -eq "da_dang_ky" } | ForEach-Object { $_.ten })

# 6. Cấu hình cho bộ giám sát (không bí mật)
if (-not $BackendPath) { $BackendPath = Join-Path $RepoRoot "sandbox/6789-quant-lab" }   # Backend Lenovo đang dùng (để so với Render)
$cfgGS = [ordered]@{ CFP_LENOVO_STATE_DIR = $stateDir; CFP_BACKEND_PATH = $BackendPath
    CFP_GIAM_SAT_DIR = (Join-Path $local "CFP-HUB69/giam-sat"); PYTHON = $Python }
$cfgPathGS = Join-Path $here "lenovo-giam-sat.json"
if ($Apply) {
    if (Test-Path $cfgPathGS) {   # không ghi đè cấu hình anh đã có (87783, 0017): ghi bản mới cạnh đó để so
        Ghi (Join-Path $here "lenovo-giam-sat.moi.json") ($cfgGS | ConvertTo-Json)
        $ev.cau_hinh_viec = "giu_ban_cu_ghi_ban_moi_canh_do"
    } else {
        Ghi $cfgPathGS ($cfgGS | ConvertTo-Json)
        $ev.cau_hinh_viec = "tao_moi"
    }
}
# 6b. Bản ghi cài đặt trên máy (riêng tư, không nằm trong Evidence công khai): chỉ những gì lần này tạo ra
if ($Apply) {
    if (-not $BanGhiDir) { $BanGhiDir = Join-Path (Split-Path $EvidenceRoot) "cai-dat-ban-ghi" }
    New-Item -ItemType Directory -Force -Path $BanGhiDir | Out-Null
    $tepTao = @()
    if ($ev.cau_hinh_viec -eq "tao_moi") { $tepTao += $cfgPathGS } else { $tepTao += (Join-Path $here "lenovo-giam-sat.moi.json") }
    $bg = [ordered]@{ schema = "cfp-cai-dat-ban-ghi-6776/1"; t_utc = $ev.t_utc; mo_ta_tac_vu = "CFP+ 6776 SANDBOX Observe"
        tac_vu_tao = $taoMoi; tep_tao = $tepTao; tac_vu_da_co_truoc = $ten }
    $bgPath = Join-Path $BanGhiDir ((Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss-fff") + ".json")
    Ghi $bgPath ($bg | ConvertTo-Json -Depth 4)
    $ev.ban_ghi = An $bgPath
}
$an = [ordered]@{}; foreach ($k in $cfgGS.Keys) { $an[$k] = An ([string]$cfgGS[$k]) }
$ev.cau_hinh_giam_sat = $an

# 7. Evidence
$dir = Join-Path $EvidenceRoot ((Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss-fff") + "/cong-khai")
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$out = Join-Path $dir "cai-dat-6776.json"
Ghi $out ($ev | ConvertTo-Json -Depth 6)
Write-Host "Evidence: $out"
foreach ($k in $ev.ke_hoach) { Write-Host ("{0}: {1}" -f $k.ten, $k.viec) }
if (-not $Apply) { Write-Host "Chưa thay đổi gì. Chạy lại với -Apply để đăng ký." }
