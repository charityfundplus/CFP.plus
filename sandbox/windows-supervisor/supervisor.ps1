# CFP+ • Supervisor chạy nền • Windows • v0.4 (bản vá Duet trên 9edf680, trước đây 6c9265a)
# Mặc định -Mode Observe: chỉ quan sát và ghi heartbeat, KHÔNG khởi động, KHÔNG dừng bất kỳ tiến trình nào.
# -Mode Enforce: chỉ KHỞI ĐỘNG thành phần đang thiếu. Không bao giờ dừng tiến trình đang chạy (không chiếm quyền Worker hiện hữu).
# Chạy thử một vòng:  powershell -NoProfile -ExecutionPolicy Bypass -File supervisor.ps1 -Config supervisor.json -Once
#
# v0.2 thêm (đều tương thích ngược với supervisor.json cũ):
#  - Mỗi vòng có try/catch: lỗi tạm thời (WMI chậm, tệp đang bị đọc) chỉ ghi TICK_ERROR, Supervisor không chết.
#  - Khởi động thành phần bằng Win32_Process.Create: tiến trình con nằm NGOÀI job của Task Scheduler,
#    nên khi tác vụ Supervisor bị dừng hoặc chạy lại, Temporal/Worker vẫn sống. Lỗi thì quay về Start-Process.
#  - Chống trùng chắc hơn: bỏ tiến trình con khớp cùng mẫu (python venv sinh 2 tiến trình), không khởi động
#    nếu cổng đã có người nghe (match sai nhưng Temporal vẫn chạy), chờ thành phần phụ thuộc (depends_on).
#  - Tạm dừng: có tệp STOP trong state_dir thì chỉ quan sát, không khởi động gì.
#  - Sao lưu data_files trước khi khởi động lại thành phần đã chết (Temporal đã dừng nên bản sao tệp nhất quán),
#    tối đa 1 lần mỗi backup_min_hours, không bao giờ xoá bản sao.
#  - Ghi heartbeat kiểu nguyên tử (tệp tạm rồi đổi tên) để Gateway/Diễn đàn không đọc phải tệp dở dang.
#
# v0.4 (theo đề xuất 87788 r6, để lõi Python cfp_selfops.py và Supervisor không lệch nhau):
#  - Heartbeat theo lược đồ chung cfp-selfops-heartbeat/1: schema, level, id_so, parent_id_so, interval_sec,
#    status (GREEN/YELLOW/RED; STALE do bên đọc tính khi quá 3 nhịp không có tin), escalations. Các trường cũ giữ nguyên.
#  - Mỗi thành phần luôn có action (thêm "ok" khi chạy bình thường). warning là mã (duplicate_no_stop), lời giải thích ở warning_text.
#  - Khởi động lỗi cả hai cách (WMI và Start-Process) ghi action "start_failed" thay vì làm hỏng cả nhịp.
#  - level, id_so, parent_id_so lấy từ supervisor.json (ID Số đã có; công cụ không cấp ID).
# v0.4.2.2 (bản vá 0013): Supervisor không đổi hành vi, chỉ nâng số phiên bản cùng bộ chạy giao việc.
# v0.4.2.1 (bản vá 0012, 87783 điểm d): chạy -Once mà Supervisor khác đang giữ khóa -> thoát 3 (trước đây 0);
#   -Once mà nhịp lỗi -> thoát 4. Chạy nền (không -Once) vẫn thoát 0 khi gặp khóa, để Task Scheduler không báo lỗi.
param(
    [string]$Config = (Join-Path $PSScriptRoot "supervisor.json"),
    [ValidateSet("Observe", "Enforce")][string]$Mode = "Observe",
    [switch]$Once
)
$ErrorActionPreference = "Stop"
$Version = "0.4.2.2"

# Không để Ctrl+C trong console (nếu có) ngắt Supervisor. Khi chạy ẩn qua Task Scheduler thì không có console; bỏ qua lỗi.
try { [Console]::TreatControlCAsInput = $true } catch {}

$cfg = Get-Content -Raw -Encoding UTF8 -Path $Config | ConvertFrom-Json
$stateDir = if ($cfg.state_dir) { $cfg.state_dir } else { Join-Path $PSScriptRoot "state" }
New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
function Opt($obj, $name, $default) { if ($obj -and ($obj.PSObject.Properties.Name -contains $name) -and $null -ne $obj.$name) { return $obj.$name } return $default }
$intervalSec = [int](Opt $cfg "interval_sec" 30)
$maxPerHour = [int](Opt $cfg "max_restarts_per_hour" 6)
$graceSec = [int](Opt $cfg "start_grace_sec" 60)
$backupMinHours = [double](Opt $cfg "backup_min_hours" 6)
# Bảng mức trạng thái giống cfp_selfops.py (87788 r6). Đổi ở đây thì đổi cả hai nơi và chạy lại kiểm thử đối chiếu.
$RedActions = @("would_start", "start_failed", "restart_limit_hold", "port_busy_no_start")
$YellowActions = @("paused_stop_file", "starting_grace", "wait_dependency", "alert_only", "backoff_wait")
$EscalateActions = @("restart_limit_hold", "port_busy_no_start")
function Now7 { (Get-Date).ToUniversalTime().AddHours(7) }
function Log($event, $data) {
    try {
        $line = [ordered]@{ t_utc7 = (Now7).ToString("yyyy-MM-ddTHH:mm:ss"); event = $event; mode = $Mode; data = $data } | ConvertTo-Json -Compress -Depth 6
        Add-Content -Path (Join-Path $stateDir ("supervisor-" + (Now7).ToString("yyyyMMdd") + ".jsonl")) -Value $line -Encoding UTF8
    } catch {}
}

# Chống chạy trùng Supervisor: một mutex duy nhất trên máy (Global), nếu không tạo được thì theo phiên (Local).
$mutex = $null
$inst = if ($cfg.instance_name) { $cfg.instance_name } else { "CFP-Supervisor" }
foreach ($name in @("Global\$inst", "Local\$inst")) {
    try { $created = $false; $mutex = New-Object System.Threading.Mutex($true, $name, [ref]$created); if ($created) { break } else { $mutex.Dispose(); $mutex = $null; Log "DUPLICATE_SUPERVISOR_EXIT" @{ mutex = $name; once = [bool]$Once }; if ($Once) { exit 3 }; exit 0 } } catch { $mutex = $null }
}
Log "SUPERVISOR_START" @{ pid = $PID; version = $Version; config = $Config }

$restarts = @{}     # tên → các thời điểm khởi động trong 1 giờ gần nhất
$lastStart = @{}    # tên → thời điểm khởi động gần nhất (để chờ start_grace_sec)
$lastBackup = @{}   # tên → thời điểm sao lưu gần nhất

# v0.4.2: cùng MỘT luật với bước đối chiếu DB, bước tạo cấu hình và bước sao lưu (nhan-dien-tien-trinh.ps1).
. (Join-Path $PSScriptRoot "nhan-dien-tien-trinh.ps1")
function Find-Component($c, $table) { return Find-CfpRoots $table $c.match }
function Port-Open($port) {
    if (-not $port) { return $null }
    try { $cl = New-Object Net.Sockets.TcpClient; $ok = $cl.ConnectAsync("127.0.0.1", [int]$port).Wait(1500); $cl.Close(); return $ok } catch { return $false }
}
function Heartbeat-Age($c) {
    if (-not $c.heartbeat_file -or -not (Test-Path $c.heartbeat_file)) { return $null }
    return [int]((Get-Date) - (Get-Item $c.heartbeat_file).LastWriteTime).TotalSeconds
}
function Backup-DataFiles($c) {
    $files = @(Opt $c "data_files" @())
    if ($files.Count -eq 0) { return }
    if ($lastBackup.ContainsKey($c.name) -and ((Get-Date) - $lastBackup[$c.name]).TotalHours -lt $backupMinHours) { return }
    $root = Opt $cfg "backup_dir" (Join-Path $stateDir "backups")
    $dest = Join-Path $root ("$($c.name)-" + (Now7).ToString("yyyyMMdd-HHmmss"))
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $copied = @()
    foreach ($f in $files) {
        foreach ($x in @($f, "$f-wal", "$f-shm")) {
            if (Test-Path -LiteralPath $x) { Copy-Item -LiteralPath $x -Destination $dest; $copied += [ordered]@{ file = $x; bytes = (Get-Item -LiteralPath $x).Length } }
        }
    }
    $lastBackup[$c.name] = Get-Date
    Log "BACKUP_BEFORE_START" @{ name = $c.name; dest = $dest; files = $copied }
}
function Start-Component($c) {
    $now = Get-Date
    $hist = @($restarts[$c.name] | Where-Object { $_ -gt $now.AddHours(-1) })
    if ($hist.Count -ge $maxPerHour) { Log "RESTART_LIMIT" @{ name = $c.name; count = $hist.Count }; return "restart_limit_hold" }
    Backup-DataFiles $c
    $logOut = Join-Path $stateDir "$($c.name).out.log"; $logErr = Join-Path $stateDir "$($c.name).err.log"
    $envSet = ""
    $envObj = Opt $c "env" $null
    if ($envObj) {
        foreach ($p in $envObj.PSObject.Properties) {
            if ($p.Name -match '(?i)token|secret|password|passwd|api_?key|private') { Log "ENV_REFUSED" @{ name = $c.name; key = $p.Name }; continue }
            $envSet += "set `"$($p.Name)=$($p.Value)`"& "
        }
    }
    $newPid = $null; $how = "wmi"
    try {
        # cmd /c giữ chuyển hướng nhật ký; Win32_Process.Create cho tiến trình cha là WmiPrvSE, ngoài job của tác vụ.
        $cmd = "cmd.exe /d /s /c `"$envSet`"$($c.exe)`" $($c.args) 1>>`"$logOut`" 2>>`"$logErr`"`""
        $startup = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ ShowWindow = [uint16]0 }
        $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = $c.workdir; ProcessStartupInformation = $startup }
        if ($r.ReturnValue -ne 0) { throw "Win32_Process.Create trả mã $($r.ReturnValue)" }
        $newPid = $r.ProcessId
    } catch {
        $how = "start-process"
        Log "WMI_START_FALLBACK" @{ name = $c.name; error = $_.Exception.Message }
        if ($envObj) { foreach ($p in $envObj.PSObject.Properties) { if ($p.Name -notmatch '(?i)token|secret|password|passwd|api_?key|private') { Set-Item -Path "Env:$($p.Name)" -Value ([string]$p.Value) } } }
        try {
            $p = Start-Process -FilePath $c.exe -ArgumentList $c.args -WorkingDirectory $c.workdir -WindowStyle Hidden -PassThru `
                -RedirectStandardOutput $logOut -RedirectStandardError $logErr
            $newPid = $p.Id
        } catch {
            $restarts[$c.name] = $hist + $now; $lastStart[$c.name] = $now   # tính vào giới hạn giờ để không thử liên tục
            Log "START_FAILED" @{ name = $c.name; error = $_.Exception.Message }
            return "start_failed"
        }
    }
    $restarts[$c.name] = $hist + $now
    $lastStart[$c.name] = $now
    Log "STARTED" @{ name = $c.name; pid = $newPid; via = $how }
    return "start"
}
function Write-Atomic($path, $text) {
    $tmp = "$path.tmp"
    Set-Content -Path $tmp -Value $text -Encoding UTF8
    Move-Item -Path $tmp -Destination $path -Force
}

$tickFailed = $false
do {
    try {
        $paused = Test-Path (Join-Path $stateDir "STOP")
        $table = @(Get-CimInstance Win32_Process)
        $status = [ordered]@{}
        $aliveNames = @{}
        foreach ($c in $cfg.components) {
            $f = Find-Component $c $table
            if ($f.roots.Count -gt 0) { $aliveNames[$c.name] = $true }
        }
        foreach ($c in $cfg.components) {
            $f = Find-Component $c $table
            $found = $f.roots
            $port = Port-Open $c.port
            $age = Heartbeat-Age $c
            $stale = ($null -ne $age -and $c.heartbeat_max_age_sec -and $age -gt [int]$c.heartbeat_max_age_sec)
            $s = [ordered]@{ pids = @($found | ForEach-Object { $_.ProcessId }); count = $found.Count; matched_all = $f.all.Count; port_open = $port; heartbeat_age_sec = $age; heartbeat_stale = $stale }
            if ($found.Count -gt 1) { $s.warning = "duplicate_no_stop"; $s.warning_text = "TRÙNG: $($found.Count) tiến trình gốc khớp; Supervisor không tự dừng, cần người vận hành xác nhận" }
            if ($found.Count -eq 0) {
                $deps = @(Opt $c "depends_on" @())
                $missing = @($deps | Where-Object { -not $aliveNames.ContainsKey($_) })
                if ($paused) { $s.action = "paused_stop_file" }
                elseif ($port -eq $true) { $s.action = "port_busy_no_start"; $s.warning_text = "Cổng $($c.port) đang có tiến trình nghe nhưng 'match' không nhận ra: KHÔNG khởi động để tránh trùng; sửa match" }
                elseif ($missing.Count -gt 0) { $s.action = "wait_dependency"; $s.waiting_for = $missing }
                elseif ($lastStart.ContainsKey($c.name) -and ((Get-Date) - $lastStart[$c.name]).TotalSeconds -lt $graceSec) { $s.action = "starting_grace" }
                elseif (@($restarts[$c.name] | Where-Object { $_ -gt (Get-Date).AddHours(-1) }).Count -ge $maxPerHour) { $s.action = "restart_limit_hold" }   # cùng thứ tự với cfp_selfops.decide
                elseif ($Mode -eq "Enforce") { $s.action = Start-Component $c }
                else { $s.action = "would_start" }
            } elseif ($stale) {
                $s.action = "alert_only"   # Worker còn chạy nhưng heartbeat cũ: chỉ báo, không dừng (bảo toàn Workflow đang chạy)
            } else { $s.action = "ok" }
            $status[$c.name] = $s
        }
        $acts = @($status.Values | ForEach-Object { $_.action })
        $unit = if (@($acts | Where-Object { $RedActions -contains $_ }).Count -gt 0) { "RED" }
            elseif ($paused -or @($acts | Where-Object { $YellowActions -contains $_ }).Count -gt 0 -or @($status.Values | Where-Object { $_.warning }).Count -gt 0) { "YELLOW" }
            else { "GREEN" }
        $esc = @()
        foreach ($n in $status.Keys) {
            if ($EscalateActions -contains $status[$n].action) { $esc += [ordered]@{ component = $n; reason = $status[$n].action } }
            if ($status[$n].warning -eq "duplicate_no_stop") { $esc += [ordered]@{ component = $n; reason = "duplicate_no_stop" } }
        }
        $hb = [ordered]@{ schema = "cfp-selfops-heartbeat/1"; t_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ"); t_utc7 = (Now7).ToString("yyyy-MM-ddTHH:mm:ss")
            level = [string](Opt $cfg "level" "SBT"); id_so = [string](Opt $cfg "id_so" ""); parent_id_so = (Opt $cfg "parent_id_so" $null)
            host = $env:COMPUTERNAME; version = $Version; mode = $Mode; paused = [bool]$paused; interval_sec = $intervalSec; supervisor_pid = $PID
            gateway_write = $false; self_ack = $false; components = $status; status = $unit; escalations = $esc }
        Write-Atomic (Join-Path $stateDir "supervisor-heartbeat.json") ($hb | ConvertTo-Json -Depth 6)
        Log "TICK" $status
    } catch {
        Log "TICK_ERROR" @{ error = $_.Exception.Message; line = $_.InvocationInfo.ScriptLineNumber }
        $tickFailed = $true
    }
    if ($Once) { break }
    Start-Sleep -Seconds $intervalSec
} while ($true)

if ($mutex) { $mutex.ReleaseMutex(); $mutex.Dispose() }
# v0.4.2.1 (87783 điểm d): -Once mà nhịp lỗi (chưa ghi heartbeat của nhịp này) thì thoát 4, không thoát 0.
if ($Once -and $tickFailed) { exit 4 }
