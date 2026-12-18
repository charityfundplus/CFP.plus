# CFP+ • Tạo supervisor.json từ Temporal và Worker ĐANG CHẠY • 6776 • SANDBOX
# Chỉ đọc tiến trình và tác vụ; chỉ ghi một tệp cấu hình nháp. Không dừng, không khởi động, không sửa tác vụ nào.
# Thay bước "sửa match bằng tay" trong README: lấy đúng exe, tham số, cổng, --db-filename từ PID 13168 và 43948,
# rồi tự kiểm mỗi mẫu 'match' khớp đúng 1 tiến trình gốc.
# Chạy: powershell -NoProfile -ExecutionPolicy Bypass -File discover-config.ps1 -TemporalPid 13168 -WorkerPid 43948
param(
    [int]$TemporalPid = 13168,
    [int]$WorkerPid = 43948,
    [string]$StateDir = "C:\Users\ai69\AppData\Local\CFP-HUB69\supervisor\state",
    [string]$BackupDir = "C:\Users\ai69\AppData\Local\CFP-HUB69\backups",
    [string]$Out = (Join-Path $PSScriptRoot "supervisor.json"),
    [string]$CheckOut = ""   # v0.4.2: ghi kết quả tự kiểm (JSON) để đưa vào Evidence công khai
)
. (Join-Path $PSScriptRoot "nhan-dien-tien-trinh.ps1")
$ErrorActionPreference = "Stop"
$secret = '(?i)token|secret|password|passwd|api_?key|private'
$table = @(Get-CimInstance Win32_Process)
function Get-P($id) { $p = $table | Where-Object { $_.ProcessId -eq $id } | Select-Object -First 1; if (-not $p) { throw "Không thấy PID $id đang chạy." }; return $p }
function Split-Cmd($cmd) {
    $cmd = $cmd.Trim()
    if ($cmd.StartsWith('"')) { $i = $cmd.IndexOf('"', 1); return @($cmd.Substring(1, $i - 1), $cmd.Substring($i + 1).Trim()) }
    $i = $cmd.IndexOf(' '); if ($i -lt 0) { return @($cmd, "") }; return @($cmd.Substring(0, $i), $cmd.Substring($i + 1).Trim())
}
$warn = @()

# Temporal
$t = Get-P $TemporalPid
$tParts = Split-Cmd $t.CommandLine
$tExe = if ($t.ExecutablePath) { $t.ExecutablePath } else { $tParts[0] }
$tArgs = $tParts[1]
# v0.4.2: mẫu neo ở ĐẦU dòng lệnh (chính chương trình là temporal/temporal.exe). Mẫu cũ không neo nên khớp cả vỏ lệnh
# (cmd/powershell) có chữ "temporal.exe server start-dev" trong dòng lệnh, làm Supervisor thấy 2 tiến trình gốc.
$tMatch = $CfpTemporalMatch
$tPort = 7233; if ($tArgs -match '--port[ =](\d+)') { $tPort = [int]$Matches[1] }
$db = $null; if ($tArgs -match '--db-filename[ =]("([^"]+)"|(\S+))') { $db = if ($Matches[2]) { $Matches[2] } else { $Matches[3] } }
if (-not $db) { $warn += "Temporal KHÔNG có --db-filename: lịch sử Workflow chỉ nằm trong bộ nhớ. Không khởi động lại Temporal trước khi xử lý." }
elseif (-not (Test-Path -LiteralPath $db)) { $warn += "Không thấy tệp $db" }
if ($tArgs -notmatch '--ip[ =]127\.0\.0\.1') { $warn += "Temporal không có --ip 127.0.0.1 trong dòng lệnh; kiểm tra cổng chỉ nghe nội bộ." }

# Worker: nếu PID là python con của launcher venv, lấy tiến trình gốc (cha cùng dòng lệnh)
$w = Get-P $WorkerPid
$parent = $table | Where-Object { $_.ProcessId -eq $w.ParentProcessId } | Select-Object -First 1
if ($parent -and $parent.Name -match '^python' -and (Split-Cmd $parent.CommandLine)[1] -eq (Split-Cmd $w.CommandLine)[1]) {
    $warn += "PID $WorkerPid là tiến trình con của launcher venv PID $($parent.ProcessId) (cùng tham số): Supervisor tính cả cặp là 1 Worker, gốc là $($parent.ProcessId)."
    $w = $parent
}
$wParts = Split-Cmd $w.CommandLine
$wExe = if ($w.ExecutablePath) { $w.ExecutablePath } else { $wParts[0] }
$wArgs = $wParts[1]
$wMatch = $null; $wDir = $null
if ($wArgs -match '(^|\s)-m\s+([\w\.]+)') { $wMatch = $CfpPythonPrefix + '(.*\s)?-m\s+' + [regex]::Escape($Matches[2]) + '(\s|$)' }
elseif ($wArgs -match '("([^"]+\.py)"|(\S+\.py))') {
    $script = if ($Matches[2]) { $Matches[2] } else { $Matches[3] }
    $wMatch = $CfpPythonPrefix + '.*' + [regex]::Escape([IO.Path]::GetFileName($script))
    if ([IO.Path]::IsPathRooted($script)) { $wDir = Split-Path -Parent $script }
}
if (-not $wMatch) { $wMatch = [regex]::Escape($wArgs); $warn += "Không nhận ra mô-đun/tệp .py của Worker; dùng toàn bộ tham số làm mẫu." }

# Run.ps1 cũ trong Task Scheduler: lấy thư mục làm việc, biến môi trường không bí mật, và tệp heartbeat
$envVars = [ordered]@{}; $runPs1 = $null; $hb = $null
foreach ($task in @(Get-ScheduledTask -ErrorAction SilentlyContinue)) {
    foreach ($a in @($task.Actions)) {
        if ("$($a.Execute) $($a.Arguments)" -match '([A-Za-z]:\\[^"]*?Run\.ps1)') {
            $runPs1 = $Matches[1]
            if (-not $wDir -and $a.WorkingDirectory) { $wDir = $a.WorkingDirectory }
        }
    }
}
if ($runPs1 -and (Test-Path -LiteralPath $runPs1)) {
    if (-not $wDir) { $wDir = Split-Path -Parent $runPs1 }
    foreach ($line in (Get-Content -LiteralPath $runPs1 -Encoding UTF8)) {
        if ($line -match '^\s*\$env:(\w+)\s*=\s*["'']([^"'']*)["'']') {
            if ($Matches[1] -match $secret) { $warn += "Bỏ qua biến $($Matches[1]) (bí mật) khỏi cấu hình." } else { $envVars[$Matches[1]] = $Matches[2] }
        }
    }
}
if (-not $wDir) { $wDir = "THAY_thu_muc_worker"; $warn += "Chưa biết thư mục làm việc của Worker: sửa workdir trước khi chuyển sang Enforce." }
if (-not $envVars.Contains("TEMPORAL_ADDRESS")) { $envVars["TEMPORAL_ADDRESS"] = "127.0.0.1:$tPort" }
foreach ($d in @($wDir, $(if ($runPs1) { Split-Path -Parent $runPs1 }))) {
    if ($d -and (Test-Path -LiteralPath $d) -and -not $hb) {
        $hb = Get-ChildItem -LiteralPath $d -Recurse -File -Depth 3 -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'heartbeat' -and $_.LastWriteTime -gt (Get-Date).AddMinutes(-60) } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    }
}

$worker = [ordered]@{ name = "worker"; match = $wMatch; exe = $wExe; args = $wArgs; workdir = $wDir; depends_on = @("temporal"); env = $envVars }
if ($hb) { $worker.heartbeat_file = $hb.FullName; $worker.heartbeat_max_age_sec = 180 } else { $warn += "Không tìm thấy tệp heartbeat của Worker (cập nhật trong 60 phút qua)." }
$temporal = [ordered]@{ name = "temporal"; match = $tMatch; exe = $tExe; args = $tArgs; workdir = $(if ($db) { Split-Path -Parent $db } else { Split-Path -Parent $tExe }); port = $tPort }
if ($db) { $temporal.data_files = @($db) }
$cfg = [ordered]@{
    _ghi_chu = "Tạo bởi discover-config.ps1 lúc $((Get-Date).ToUniversalTime().AddHours(7).ToString('yyyy-MM-dd HH:mm')) UTC+7 từ PID $TemporalPid và $WorkerPid. Kiểm lại trước khi dùng."
    instance_name = "CFP-Supervisor"; state_dir = $StateDir; backup_dir = $BackupDir
    interval_sec = 30; start_grace_sec = 60; max_restarts_per_hour = 6; backup_min_hours = 6
    components = @($temporal, $worker)
}

# Tự kiểm: mỗi mẫu phải khớp đúng 1 tiến trình gốc, và đúng PID đang chạy. Cùng hàm với Supervisor (Find-CfpRoots).
# v0.4.2: bản trước trả mảng trần từ hàm; ở PowerShell 5.1 mảng 1 phần tử thành đối tượng đơn không có .Count -> luôn CHƯA ĐẠT.
$ok = $true; $selfChecks = @()
foreach ($c in @($temporal, $worker)) {
    $want = if ($c.name -eq "temporal") { [int]$t.ProcessId } else { [int]$w.ProcessId }
    $r = Test-CfpRule $table $c.name $c.match $want
    $selfChecks += $r
    if (-not $r.ok) { $ok = $false }
    Write-Host ("  [" + $(if ($r.ok) { "ĐẠT" } else { "CHƯA ĐẠT" }) + "] $($c.name): mẫu khớp $($r.roots) tiến trình gốc (" + (@($r.root_pids) -join ", ") + "), cần đúng PID $want")
}
if ($CheckOut) {
    [ordered]@{ schema = "cfp-discover-selfcheck/1"; rule = $CfpRuleVersion; t_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ"); ok = $ok
        temporal_pid = [int]$t.ProcessId; worker_pid = [int]$w.ProcessId; worker_pid_given = $WorkerPid; checks = $selfChecks; warnings = $warn } | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $CheckOut -Encoding UTF8
}
if (Test-Path -LiteralPath $Out) { $Out = [IO.Path]::ChangeExtension($Out, ".draft.json"); Write-Host "Đã có supervisor.json, không ghi đè. Ghi bản nháp: $Out" }
$cfg | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $Out -Encoding UTF8
foreach ($x in $warn) { Write-Host "  LƯU Ý: $x" }
Write-Host "Đã ghi: $Out"
Write-Host $(if ($ok) { "Mẫu nhận diện đúng. Bước tiếp: supervisor.ps1 -Config `"$Out`" -Once (Observe)." } else { "Mẫu chưa đúng: KHÔNG dùng Enforce cho tới khi sửa." })
if (-not $ok) { exit 1 }
