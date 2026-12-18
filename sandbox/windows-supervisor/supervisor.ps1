# CFP+ • Supervisor chạy nền • Windows
# Mặc định -Mode Observe: chỉ quan sát và ghi heartbeat, KHÔNG khởi động, KHÔNG dừng bất kỳ tiến trình nào.
# -Mode Enforce: chỉ KHỞI ĐỘNG thành phần đang thiếu. Không bao giờ dừng tiến trình đang chạy (không chiếm quyền Worker hiện hữu).
# Chạy thử một vòng:  powershell -NoProfile -ExecutionPolicy Bypass -File supervisor.ps1 -Config supervisor.json -Once
param(
    [string]$Config = (Join-Path $PSScriptRoot "supervisor.json"),
    [ValidateSet("Observe", "Enforce")][string]$Mode = "Observe",
    [switch]$Once
)
$ErrorActionPreference = "Stop"

# Không để Ctrl+C trong console (nếu có) ngắt Supervisor. Khi chạy ẩn qua Task Scheduler thì không có console; bỏ qua lỗi.
try { [Console]::TreatControlCAsInput = $true } catch {}

$cfg = Get-Content -Raw -Path $Config | ConvertFrom-Json
$stateDir = if ($cfg.state_dir) { $cfg.state_dir } else { Join-Path $PSScriptRoot "state" }
New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
function Now7 { (Get-Date).ToUniversalTime().AddHours(7) }
function Log($event, $data) {
    $line = [ordered]@{ t_utc7 = (Now7).ToString("yyyy-MM-ddTHH:mm:ss"); event = $event; mode = $Mode; data = $data } | ConvertTo-Json -Compress -Depth 5
    Add-Content -Path (Join-Path $stateDir ("supervisor-" + (Now7).ToString("yyyyMMdd") + ".jsonl")) -Value $line -Encoding UTF8
}

# Chống chạy trùng Supervisor: một mutex duy nhất trên máy (Global), nếu không tạo được thì theo phiên (Local).
$mutex = $null
$inst = if ($cfg.instance_name) { $cfg.instance_name } else { "CFP-Supervisor" }
foreach ($name in @("Global\$inst", "Local\$inst")) {
    try { $created = $false; $mutex = New-Object System.Threading.Mutex($true, $name, [ref]$created); if ($created) { break } else { $mutex.Dispose(); $mutex = $null; Log "DUPLICATE_SUPERVISOR_EXIT" @{ mutex = $name }; exit 0 } } catch { $mutex = $null }
}

$restarts = @{}   # tên → danh sách thời điểm khởi động lại trong 1 giờ gần nhất
function Find-Component($c) {
    $p = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -match $c.match }
    return @($p)
}
function Port-Open($port) {
    if (-not $port) { return $null }
    try { $cl = New-Object Net.Sockets.TcpClient; $ok = $cl.ConnectAsync("127.0.0.1", [int]$port).Wait(1500); $cl.Close(); return $ok } catch { return $false }
}
function Heartbeat-Age($c) {
    if (-not $c.heartbeat_file -or -not (Test-Path $c.heartbeat_file)) { return $null }
    return [int]((Get-Date) - (Get-Item $c.heartbeat_file).LastWriteTime).TotalSeconds
}
function Start-Component($c) {
    $now = Get-Date
    $hist = @($restarts[$c.name] | Where-Object { $_ -gt $now.AddHours(-1) })
    if ($hist.Count -ge [int]$cfg.max_restarts_per_hour) { Log "RESTART_LIMIT" @{ name = $c.name; count = $hist.Count }; return }
    $logOut = Join-Path $stateDir "$($c.name).out.log"; $logErr = Join-Path $stateDir "$($c.name).err.log"
    # Cửa sổ ẩn + tiến trình riêng: đóng console khác không ảnh hưởng thành phần này.
    $p = Start-Process -FilePath $c.exe -ArgumentList $c.args -WorkingDirectory $c.workdir -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $logOut -RedirectStandardError $logErr
    $restarts[$c.name] = $hist + $now
    Log "STARTED" @{ name = $c.name; pid = $p.Id }
}

do {
    $status = [ordered]@{}
    foreach ($c in $cfg.components) {
        $found = Find-Component $c
        $port = Port-Open $c.port
        $age = Heartbeat-Age $c
        $stale = ($null -ne $age -and $c.heartbeat_max_age_sec -and $age -gt [int]$c.heartbeat_max_age_sec)
        $s = [ordered]@{ pids = @($found | ForEach-Object { $_.ProcessId }); count = $found.Count; port_open = $port; heartbeat_age_sec = $age; heartbeat_stale = $stale }
        if ($found.Count -gt 1) { $s.warning = "TRÙNG: $($found.Count) tiến trình khớp; Supervisor không tự dừng, cần người vận hành xác nhận" }
        if ($found.Count -eq 0) {
            if ($Mode -eq "Enforce") { Start-Component $c; $s.action = "start" } else { $s.action = "would_start" }
        } elseif ($stale) {
            $s.action = "alert_only"   # Worker còn chạy nhưng heartbeat cũ: chỉ báo, không dừng (bảo toàn Workflow đang chạy)
        }
        $status[$c.name] = $s
    }
    $hb = [ordered]@{ t_utc7 = (Now7).ToString("yyyy-MM-ddTHH:mm:ss"); mode = $Mode; supervisor_pid = $PID; components = $status }
    $hb | ConvertTo-Json -Depth 6 | Set-Content -Path (Join-Path $stateDir "supervisor-heartbeat.json") -Encoding UTF8
    Log "TICK" $status
    if ($Once) { break }
    Start-Sleep -Seconds ([int]$cfg.interval_sec)
} while ($true)

if ($mutex) { $mutex.ReleaseMutex(); $mutex.Dispose() }
