# CFP+ • Kiểm chứng khả năng phục hồi của Supervisor v0.4 • 6776 • SANDBOX
# Mỗi lần chạy ghi Evidence JSON + SHA256 vào <state_dir>\evidence cho 87783 và 686. Không xoá tệp nào.
#   -Scenario Canary          Worker ngừng (mô phỏng an toàn): Supervisor THỬ riêng (mutex riêng, thư mục riêng) giám sát một tiến trình
#                             "canary"; script dừng canary và đo thời gian mở lại. KHÔNG đụng Temporal, Worker hay Supervisor thật.
#   -Scenario NetworkLoss     Mất mạng: ghi PID, anh (hoặc người ở máy) tắt Wi-Fi/rút cáp trong -WaitSeconds rồi bật lại;
#                             đạt khi không thành phần nào bị mở lại, PID giữ nguyên, heartbeat Worker chạy lại sau khi có mạng.
#   -Scenario SupervisorCrash Supervisor lỗi: dừng ĐÚNG tiến trình supervisor.ps1 (cần -Apply). Đạt khi Task Scheduler mở lại
#                             Supervisor trong 7 phút và Temporal/Worker giữ nguyên PID.
#   -Scenario Reboot -Phase Before|After   Windows khởi động lại. Before CHỈ chạy khi backup-temporal-db.ps1 đã PASS
#                             trong 24 giờ, CÓ chạy thử Temporal trên bản khôi phục (gate_open=true) và Evidence khớp SHA256.
#   -Scenario WorkerStop      Dừng Worker THẬT một lần (cần -Apply -AllowWorkerInterruption và Human Governance duyệt trước).
param(
    [Parameter(Mandatory = $true)][ValidateSet("Canary", "NetworkLoss", "SupervisorCrash", "Reboot", "WorkerStop")][string]$Scenario,
    [string]$Config = (Join-Path $PSScriptRoot "supervisor.json"),
    [ValidateSet("Before", "After")][string]$Phase = "Before",
    [string]$BackupRoot = "C:\Users\ai69\AppData\Local\CFP-HUB69\backups",
    [string]$GatewayUrl = "https://cfp-forum-office-sandbox-p0.onrender.com/sbt-api/health",
    [int]$WaitSeconds = 180,
    [switch]$Apply,
    [switch]$AllowWorkerInterruption
)
$ErrorActionPreference = "Stop"
$stamp = (Get-Date).ToUniversalTime().AddHours(7).ToString("yyyyMMdd-HHmmss")
$ev = [ordered]@{ schema = "cfp-supervisor-recovery/1"; scenario = $Scenario; phase = $Phase; host = $env:COMPUTERNAME; t_utc7 = $stamp; checks = @(); verdict = $null }
function Check($name, [bool]$ok, $detail) { $script:ev.checks += [ordered]@{ check = $name; ok = $ok; detail = "$detail" }; Write-Host ("  [" + $(if ($ok) { "ĐẠT" } else { "CHƯA ĐẠT" }) + "] $name • $detail") }
function Save($dir) {
    $script:ev.verdict = if ($script:ev.checks.Count -gt 0 -and @($script:ev.checks | Where-Object { -not $_.ok }).Count -eq 0) { "PASS (tự kiểm, chờ 87783)" } else { "FAIL" }
    $d = Join-Path $dir "evidence"; New-Item -ItemType Directory -Force -Path $d | Out-Null
    $f = Join-Path $d ("recovery-" + $Scenario.ToLower() + $(if ($Scenario -eq "Reboot") { "-" + $Phase.ToLower() }) + "-$stamp.json")
    $script:ev | ConvertTo-Json -Depth 8 | Set-Content -Path $f -Encoding UTF8
    Write-Host "Kết luận: $($script:ev.verdict)"; Write-Host "Evidence: $f"; Write-Host ("SHA256  : " + (Get-FileHash $f -Algorithm SHA256).Hash)
}
function Read-Hb($stateDir) { $p = Join-Path $stateDir "supervisor-heartbeat.json"; if (-not (Test-Path $p)) { return $null }; try { return Get-Content -Raw -Encoding UTF8 $p | ConvertFrom-Json } catch { return $null } }
function Pids($hb, $name) { if (-not $hb -or -not $hb.components.$name) { return "" }; return (@($hb.components.$name.pids) -join ",") }
function Wait-For([scriptblock]$cond, [int]$sec) { $end = (Get-Date).AddSeconds($sec); while ((Get-Date) -lt $end) { $r = & $cond; if ($r) { return $r }; Start-Sleep -Seconds 2 }; return $null }
function Gateway { try { $r = Invoke-WebRequest -Uri $GatewayUrl -UseBasicParsing -TimeoutSec 15; return [int]$r.StatusCode } catch { return "lỗi: $($_.Exception.Message)" } }
$ps = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
if (-not (Test-Path -LiteralPath $ps)) { $ps = (Get-Process -Id $PID).Path }

# ---------------------------------------------------------------- Canary: Supervisor thử riêng
if ($Scenario -eq "Canary") {
    $root = Join-Path ([IO.Path]::GetTempPath()) "cfp-supervisor-test\$stamp"; New-Item -ItemType Directory -Force -Path $root | Out-Null
    $marker = "CFP-CANARY-$stamp"
    $cfg = [ordered]@{ instance_name = "CFP-Supervisor-TEST-$stamp"; state_dir = $root; interval_sec = 3; start_grace_sec = 5; max_restarts_per_hour = 20
        components = @([ordered]@{ name = "canary"; match = [regex]::Escape($marker); exe = $ps
            args = "-NoProfile -NonInteractive -Command Start-Sleep -Seconds 86400; '$marker'"; workdir = $root }) }
    $cfgFile = Join-Path $root "test.json"; $cfg | ConvertTo-Json -Depth 5 | Set-Content -Path $cfgFile -Encoding UTF8
    $sp = @{ FilePath = $ps; ArgumentList = @("-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", "`"$(Join-Path $PSScriptRoot 'supervisor.ps1')`"", "-Config", "`"$cfgFile`"", "-Mode", "Enforce"); PassThru = $true }
    if ($env:OS -eq "Windows_NT") { $sp.WindowStyle = "Hidden" }
    $sup = Start-Process @sp
    $ev.test_dir = $root; $ev.test_supervisor_pid = $sup.Id
    try {
        $p1 = Wait-For { $h = Read-Hb $root; $x = Pids $h "canary"; if ($x) { $x } } 90
        Check "Supervisor thử mở canary" ([bool]$p1) "PID $p1"
        if ($p1) {
            $t0 = Get-Date
            # Dừng cả cây canary (cmd.exe bọc ngoài + powershell bên trong), chỉ tiến trình mang dấu của kịch bản này
            foreach ($c in @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -match [regex]::Escape($marker) -and $_.CommandLine -notmatch 'supervisor\.ps1' })) { Stop-Process -Id $c.ProcessId -Force -ErrorAction SilentlyContinue }
            $p2 = Wait-For { $h = Read-Hb $root; $x = Pids $h "canary"; if ($x -and $x -ne $p1) { $x } } 90
            Check "Canary bị dừng được Supervisor mở lại" ([bool]$p2) "PID cũ $p1 → mới $p2 sau $([int]((Get-Date) - $t0).TotalSeconds) giây"
            $starts = @(Get-ChildItem $root -Filter "supervisor-*.jsonl" | Get-Content -Encoding UTF8 | Where-Object { $_ -match '"event":"STARTED"' })
            Check "Nhật ký ghi mỗi lần mở" ($starts.Count -ge 2) "$($starts.Count) sự kiện STARTED"
            $h = Read-Hb $root
            Check "Không mở trùng canary" (@($h.components.canary.pids).Count -eq 1) "count=$($h.components.canary.count)"
        }
    } finally {
        if (-not $sup.HasExited) { Stop-Process -Id $sup.Id -Force }   # Supervisor THỬ do kịch bản này mở
        Start-Sleep -Seconds 1
        foreach ($c in @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -match [regex]::Escape($marker) })) { Stop-Process -Id $c.ProcessId -Force -ErrorAction SilentlyContinue }
    }
    Save $root; exit
}

$cfg = Get-Content -Raw -Encoding UTF8 $Config | ConvertFrom-Json
$stateDir = $cfg.state_dir
$h0 = Read-Hb $stateDir
if (-not $h0) { throw "Chưa có supervisor-heartbeat.json trong $stateDir. Supervisor thật cần đang chạy." }
$names = @($cfg.components | ForEach-Object { $_.name })
$before = [ordered]@{}; foreach ($n in $names) { $before[$n] = Pids $h0 $n }
$ev.before = $before
function Starts-Since($t) { @(Get-ChildItem $stateDir -Filter "supervisor-*.jsonl" | Get-Content -Encoding UTF8 | ForEach-Object { try { $_ | ConvertFrom-Json } catch {} } | Where-Object { $_.event -eq "STARTED" -and [datetime]$_.t_utc7 -ge $t }) }
$t0utc7 = (Get-Date).ToUniversalTime().AddHours(7)

# ---------------------------------------------------------------- Mất mạng
if ($Scenario -eq "NetworkLoss") {
    $ev.gateway_before = Gateway
    Write-Host "PID trước: $(($before.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join '; ')"
    Write-Host "Trong $WaitSeconds giây tới: tắt Wi-Fi hoặc rút cáp mạng khoảng 1-2 phút, rồi bật lại. Script tự đo."
    $lossSeen = $false; $end = (Get-Date).AddSeconds($WaitSeconds)
    while ((Get-Date) -lt $end) { if ((Gateway) -isnot [int]) { $lossSeen = $true }; Start-Sleep -Seconds 10 }
    Start-Sleep -Seconds 60
    $h1 = Read-Hb $stateDir
    Check "Đã quan sát được lúc mất mạng" $lossSeen "Gateway trước: $($ev.gateway_before)"
    foreach ($n in $names) { Check "$n giữ nguyên PID" ((Pids $h1 $n) -eq $before[$n]) "trước $($before[$n]), sau $(Pids $h1 $n)" }
    $st = Starts-Since $t0utc7
    Check "Supervisor không mở lại thành phần nào vì mất mạng" ($st.Count -eq 0) "$($st.Count) sự kiện STARTED"
    $w = $h1.components.worker
    if ($w -and $null -ne $w.heartbeat_age_sec) { Check "Heartbeat Worker chạy lại sau khi có mạng" (-not $w.heartbeat_stale) "tuổi $($w.heartbeat_age_sec) giây" }
    $g = Gateway; Check "Gateway 3.0 trả lời lại" ($g -eq 200) "HTTP $g"
    Save $stateDir; exit
}

# ---------------------------------------------------------------- Supervisor lỗi
if ($Scenario -eq "SupervisorCrash") {
    $sp = [int]$h0.supervisor_pid
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$sp"
    if (-not $proc -or $proc.CommandLine -notmatch '(?i)supervisor\.ps1') { throw "PID $sp không phải supervisor.ps1 đang chạy; không dừng gì." }
    Write-Host "Sẽ dừng Supervisor PID $sp. Temporal/Worker không bị đụng: $(($before.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join '; ')"
    if (-not $Apply) { Write-Host "Chưa làm gì. Thêm -Apply để chạy."; exit }
    $t0 = Get-Date
    Stop-Process -Id $sp -Force   # chỉ đúng tiến trình supervisor.ps1 đã kiểm ở trên
    $np = Wait-For { $h = Read-Hb $stateDir; if ($h -and [int]$h.supervisor_pid -ne $sp -and ([datetime]$h.t_utc).ToUniversalTime() -gt $t0.ToUniversalTime()) { [int]$h.supervisor_pid } } 420
    Check "Task Scheduler mở lại Supervisor" ([bool]$np) "PID cũ $sp → mới $np sau $([int]((Get-Date) - $t0).TotalSeconds) giây"
    $h1 = Read-Hb $stateDir
    foreach ($n in $names) { Check "$n giữ nguyên PID" ((Pids $h1 $n) -eq $before[$n]) "trước $($before[$n]), sau $(Pids $h1 $n)" }
    Save $stateDir; exit
}

# ---------------------------------------------------------------- Windows khởi động lại
if ($Scenario -eq "Reboot") {
    $snapFile = Join-Path $stateDir "reboot-before.json"
    $boot = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToUniversalTime().ToString("o")
    $db = @($cfg.components | ForEach-Object { $_.data_files } | Where-Object { $_ }) | Select-Object -First 1
    $tc = $cfg.components | Where-Object { $_.name -eq "temporal" } | Select-Object -First 1
    function WfCount { $res = [ordered]@{}; if (-not $tc -or -not (Test-Path -LiteralPath $tc.exe)) { return $res }
        foreach ($l in @(& $tc.exe operator namespace list --address "127.0.0.1:$($tc.port)" -o jsonl 2>$null)) { try { $n = $l | ConvertFrom-Json; $nm = if ($n.namespaceInfo) { $n.namespaceInfo.name } else { $n.name }
            if ($nm -and $nm -ne "temporal-system") { $res[$nm] = [long]((& $tc.exe workflow count --address "127.0.0.1:$($tc.port)" --namespace $nm -o json 2>$null | Out-String | ConvertFrom-Json).count) } } catch {} }
        return $res }
    if ($Phase -eq "Before") {
        $last = Join-Path $BackupRoot "LAST_RESTORE_TEST.json"
        $gate = if (Test-Path $last) { Get-Content -Raw -Encoding UTF8 $last | ConvertFrom-Json } else { $null }
        $age = if ($gate) { ((Get-Date) - [datetime]::ParseExact($gate.t_utc7, "yyyyMMdd-HHmmss", $null).AddHours(-7).ToLocalTime()).TotalHours } else { 999 }
        # v0.3: không tin riêng LAST_RESTORE_TEST.json; đọc lại Evidence gốc, kiểm SHA256 và mục serve_test.
        $evOk = $false; $evDetail = "chưa có Evidence"
        if ($gate -and $gate.evidence -and (Test-Path -LiteralPath $gate.evidence)) {
            $shaNow = (Get-FileHash -LiteralPath $gate.evidence -Algorithm SHA256).Hash
            $evj = Get-Content -Raw -Encoding UTF8 -LiteralPath $gate.evidence | ConvertFrom-Json
            $sv = $evj.serve_test
            # v0.4: cùng điều kiện với verify_restore_gate của cfp_selfops.py (87788 r6), cộng so sánh từng namespace.
            $evOk = ($shaNow -eq $gate.sha256) -and ($evj.verdict -ceq "PASS") -and ($evj.gate_open -eq $true) -and ($sv.required -eq $true) -and ($sv.ran -eq $true) -and ($sv.ok -eq $true) -and
                ($sv.temp_stopped -eq $true) -and ($sv.live_unaffected -eq $true) -and ($sv.live_readable -eq $true) -and ($sv.restored_readable -eq $true) -and ($sv.restored_ge_live -eq $true) -and
                ($null -ne $sv.workflows_live) -and ($null -ne $sv.workflows_restored) -and ([long]$sv.workflows_restored -ge [long]$sv.workflows_live)
            $evDetail = "SHA256 " + $(if ($shaNow -eq $gate.sha256) { "khớp" } else { "KHÔNG khớp" }) + ", chạy thử Temporal: " + $(if ($sv.ok -eq $true) { "ĐẠT" } elseif ($sv.ran -eq $true) { "CHƯA ĐẠT" } else { "không chạy" }) + ", Workflow khôi phục/đang chạy: $($sv.workflows_restored)/$($sv.workflows_live)"
        }
        $fresh = $gate -and $gate.verdict -ceq "PASS" -and $gate.gate_open -eq $true -and $gate.serve_test_ok -eq $true -and $evOk -and $age -lt 24
        Check "Sao lưu + khôi phục thử ĐẠT trong 24 giờ, có chạy thử Temporal trên bản khôi phục" ([bool]$fresh) $(if ($gate) { "$($gate.verdict) lúc $($gate.t_utc7) • gate_open=$($gate.gate_open) • $evDetail" } else { "chưa có; chạy backup-temporal-db.ps1 (không -NoServeTest) trước" })
        if (-not $fresh) { Write-Host "DỪNG: chưa được thử khởi động lại Windows."; Save $stateDir; exit 1 }
        $snap = [ordered]@{ t_utc = (Get-Date).ToUniversalTime().ToString("o"); boot = $boot; pids = $before; db = $db; db_bytes = $(if ($db -and (Test-Path -LiteralPath $db)) { (Get-Item -LiteralPath $db).Length }); workflows = (WfCount); backup = $gate.backup }
        $snap | ConvertTo-Json -Depth 5 | Set-Content -Path $snapFile -Encoding UTF8
        Check "Đã chụp trạng thái trước khi khởi động lại" $true ("Workflow: " + (($snap.workflows.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join ", "))
        Write-Host "Bước tiếp (cần người ở máy): khởi động lại Windows. Chờ 5 phút TRƯỚC khi đăng nhập, rồi chạy -Phase After."
        Save $stateDir; exit
    }
    if (-not (Test-Path $snapFile)) { throw "Chưa có reboot-before.json; chạy -Phase Before trước." }
    $b = Get-Content -Raw -Encoding UTF8 $snapFile | ConvertFrom-Json
    Check "Máy đã khởi động lại sau lúc chụp" ([datetime]$boot -gt [datetime]$b.t_utc) "boot $boot"
    $sp = Get-CimInstance Win32_Process -Filter "ProcessId=$([int]$h0.supervisor_pid)"
    Check "Supervisor đang chạy" ([bool]$sp) "PID $($h0.supervisor_pid)"
    $explorer = @(Get-CimInstance Win32_Process -Filter "Name='explorer.exe'" | Sort-Object CreationDate | Select-Object -First 1)
    if ($sp -and $explorer.Count) { Check "Supervisor tự chạy trước khi đăng nhập (S4U + AtStartup)" ($sp.CreationDate -lt $explorer[0].CreationDate) "Supervisor $($sp.CreationDate) • đăng nhập $($explorer[0].CreationDate)" }
    foreach ($n in $names) { $c = $h0.components.$n; Check "$n sống lại sau khởi động" ($c -and $c.count -eq 1) "PID $(Pids $h0 $n)" }
    if ($b.db -and (Test-Path -LiteralPath $b.db)) { $sz = (Get-Item -LiteralPath $b.db).Length; Check "temporal.db còn nguyên" ($sz -ge [long]$b.db_bytes) "trước $($b.db_bytes) byte, sau $sz" }
    $wf = WfCount
    foreach ($p in @($b.workflows.PSObject.Properties)) { Check "Lịch sử Workflow namespace $($p.Name) không giảm" ($wf.Contains($p.Name) -and $wf[$p.Name] -ge [long]$p.Value) "trước $($p.Value), sau $($wf[$p.Name])" }
    Save $stateDir; exit
}

# ---------------------------------------------------------------- Dừng Worker thật (Human Governance)
if ($Scenario -eq "WorkerStop") {
    Write-Host "Worker PID $($before['worker']). Kịch bản này DỪNG Worker thật một lần để đo phục hồi."
    if (-not ($Apply -and $AllowWorkerInterruption)) { Write-Host "Chưa làm gì. Chỉ chạy khi Human Governance đã duyệt, kèm -Apply -AllowWorkerInterruption."; exit }
    if ($h0.mode -ne "Enforce") { throw "Supervisor đang ở $($h0.mode); Worker sẽ không được mở lại. Chuyển Enforce trước." }
    $wc = $cfg.components | Where-Object { $_.name -eq "worker" } | Select-Object -First 1
    $t0 = Get-Date
    foreach ($p in @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -match $wc.match })) { Stop-Process -Id $p.ProcessId -Force }
    $np = Wait-For { $h = Read-Hb $stateDir; $x = Pids $h "worker"; if ($x -and $x -ne $before["worker"]) { $x } } 240
    Check "Supervisor mở lại Worker" ([bool]$np) "PID cũ $($before['worker']) → mới $np sau $([int]((Get-Date) - $t0).TotalSeconds) giây"
    Check "Temporal giữ nguyên" ((Pids (Read-Hb $stateDir) "temporal") -eq $before["temporal"]) "PID $($before['temporal'])"
    Save $stateDir; exit
}
