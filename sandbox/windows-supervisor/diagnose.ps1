# CFP+ • Chẩn đoán Supervisor trên Windows • CHỈ ĐỌC
# Không dừng, không khởi động, không sửa tác vụ hay tiến trình nào. Chỉ thu Evidence vào thư mục -Out.
# Chạy:  powershell -NoProfile -ExecutionPolicy Bypass -File diagnose.ps1 -RunPs1 "C:\đường\dẫn\Run.ps1"
param(
    [string]$RunPs1 = "",
    [string]$Out = (Join-Path $PSScriptRoot "evidence"),
    [string]$TaskFilter = "CFP|Run|Supervisor|Temporal|Worker|6776|505"
)
$ErrorActionPreference = "Continue"
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$stamp = (Get-Date).ToUniversalTime().AddHours(7).ToString("yyyyMMdd-HHmmss")
$report = [ordered]@{ generated_utc7 = $stamp; host = $env:COMPUTERNAME; user = "$env:USERDOMAIN\$env:USERNAME"; ps_version = "$($PSVersionTable.PSVersion)" }

# 1. Tác vụ Task Scheduler liên quan: cấu hình đầy đủ + kết quả lần chạy cuối
$tasks = @()
foreach ($t in (Get-ScheduledTask | Where-Object { $_.TaskName -match $TaskFilter -or $_.TaskPath -match $TaskFilter })) {
    $info = $t | Get-ScheduledTaskInfo
    $xmlPath = Join-Path $Out ("task-" + ($t.TaskName -replace '[^\w\-]', '_') + ".xml")
    Export-ScheduledTask -TaskName $t.TaskName -TaskPath $t.TaskPath | Set-Content -Path $xmlPath -Encoding UTF8
    $tasks += [ordered]@{
        name = $t.TaskPath + $t.TaskName; state = "$($t.State)"
        logon_type = "$($t.Principal.LogonType)"; run_level = "$($t.Principal.RunLevel)"
        actions = @($t.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" })
        multiple_instances = "$($t.Settings.MultipleInstances)"; execution_time_limit = "$($t.Settings.ExecutionTimeLimit)"
        restart_count = $t.Settings.RestartCount; restart_interval = "$($t.Settings.RestartInterval)"
        last_run = "$($info.LastRunTime)"; last_result_hex = ('0x{0:X8}' -f $info.LastTaskResult); xml = $xmlPath
    }
}
$report.tasks = $tasks

# 2. Nhật ký Task Scheduler (có thể đang tắt; khi đó ghi rõ)
try {
    $ev = Get-WinEvent -LogName "Microsoft-Windows-TaskScheduler/Operational" -MaxEvents 300 -ErrorAction Stop |
        Where-Object { $_.Message -match $TaskFilter } | Select-Object -First 60
    $report.task_events = @($ev | ForEach-Object { [ordered]@{ time = "$($_.TimeCreated)"; id = $_.Id; msg = ($_.Message -split "`n")[0] } })
} catch { $report.task_events = "Không đọc được nhật ký Operational (có thể đang tắt): $($_.Exception.Message)" }

# 3. Tiến trình Temporal / Python / PowerShell: dòng lệnh, tiến trình cha, có cửa sổ console hay không
$procs = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "temporal|python|Run\.ps1|supervisor" }
$report.processes = @($procs | ForEach-Object {
    $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($_.ParentProcessId)" -ErrorAction SilentlyContinue
    [ordered]@{ pid = $_.ProcessId; name = $_.Name; started = "$($_.CreationDate)"; session = $_.SessionId
        parent_pid = $_.ParentProcessId; parent_name = $parent.Name; cmd = $_.CommandLine }
})

# 4. Đọc Run.ps1 (nếu có) và đánh dấu các mẫu dễ gây ngắt hoặc mất dữ liệu
if ($RunPs1 -and (Test-Path $RunPs1)) {
    $src = Get-Content -Raw -Path $RunPs1
    $report.run_ps1 = [ordered]@{ path = $RunPs1; sha256 = (Get-FileHash $RunPs1 -Algorithm SHA256).Hash; findings = @() }
    $rules = @(
        @("start-dev(?![^\r\n]*--db-filename)", "temporal start-dev KHÔNG có --db-filename: lịch sử Workflow chỉ nằm trong bộ nhớ, mất khi Temporal khởi động lại"),
        @("-NoNewWindow", "Start-Process -NoNewWindow: tiến trình con dùng chung console; đóng console hoặc Ctrl+C sẽ ngắt cả nhóm"),
        @("Read-Host|pause|\[Console\]::ReadKey", "Chờ phím: không chạy được khi không có người/không có console"),
        @("Stop-Process|taskkill|Kill\(\)", "Có lệnh dừng tiến trình: kiểm tra có dừng nhầm Worker/Temporal không"),
        @("\bexit\b", "Có lệnh exit: kiểm tra Supervisor có tự thoát sau khi khởi động xong không"),
        @("Start-Sleep\s+-?s?\w*\s*5\b", "Có Start-Sleep 5: đối chiếu với mốc ngắt 5 giây"),
        @("Wait-Process|while\s*\(", "Có vòng lặp/chờ: Supervisor cần một vòng lặp sống lâu, nếu không sẽ kết thúc ngay")
    )
    foreach ($r in $rules) { if ($src -match $r[0]) { $report.run_ps1.findings += $r[1] } }
} else { $report.run_ps1 = "Chưa cung cấp -RunPs1 hoặc không tìm thấy tệp" }

# 5. Diễn giải mã 0xC000013A
$report.note_0xC000013A = "STATUS_CONTROL_C_EXIT: tiến trình bị kết thúc do Ctrl+C/Ctrl+Break hoặc console bị đóng (CTRL_CLOSE/LOGOFF). Windows cho trình xử lý khoảng 5 giây rồi buộc tắt, khớp mốc 5 giây đã quan sát. Nguyên nhân thường gặp: tác vụ chạy kiểu Interactive có cửa sổ console bị đóng; Supervisor được mở từ một cửa sổ PowerShell/Terminal rồi cửa sổ đó đóng; đăng xuất; hoặc một script khác gửi Ctrl+C vào cùng console."

$file = Join-Path $Out "diagnose-$stamp.json"
$report | ConvertTo-Json -Depth 6 | Set-Content -Path $file -Encoding UTF8
Write-Host "Đã ghi Evidence: $file"
Write-Host ("SHA256: " + (Get-FileHash $file -Algorithm SHA256).Hash)
