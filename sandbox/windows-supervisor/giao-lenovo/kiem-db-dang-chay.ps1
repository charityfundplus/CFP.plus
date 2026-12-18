# CFP+ • Đối chiếu Temporal đang chạy dùng đúng tệp temporal.db sẽ được sao lưu • CHỈ ĐỌC • 6776 • v0.4.2
# Lưu ý 3 của 87783: trước khi sao lưu, chứng minh tiến trình Temporal đang chạy mở đúng tệp DbPath.
# Không dừng, không khởi động, không ghi gì ngoài một tệp Evidence JSON.
param(
    [string]$DbPath = "C:\Users\ai69\AppData\Local\CFP-HUB69\Temporal\temporal.db",
    [int]$ExpectTemporalPid = 13168,
    [int]$ExpectWorkerPid = 43948,
    [string]$Out = ""
)
$ErrorActionPreference = "Stop"
$ev = [ordered]@{ schema = "cfp-lenovo-precheck/1"; t_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    host = $env:COMPUTERNAME; ps_version = "$($PSVersionTable.PSVersion)"; ps_edition = "$($PSVersionTable.PSEdition)"
    db_expected = $DbPath; checks = @(); verdict = $null }
function Check($name, [bool]$ok, $detail, $part = "core") {
    $script:ev.checks += [ordered]@{ check = $name; ok = $ok; part = $part; detail = "$detail" }
    Write-Host ("  [" + $(if ($ok) { "ĐẠT" } elseif ($part -eq "info") { "LƯU Ý" } else { "CHƯA ĐẠT" }) + "] $name • $detail")
}
function Norm($p) { try { return [IO.Path]::GetFullPath($p).TrimEnd('\', '/') } catch { return $null } }
$table = @(Get-CimInstance Win32_Process)
# Chỉ tính tiến trình mà chính chương trình là temporal(.exe); một vỏ lệnh có chữ "server start-dev" trong dòng lệnh không tính.
# v0.4.2: cùng MỘT luật với bước tạo cấu hình, bước sao lưu và Supervisor (nhan-dien-tien-trinh.ps1).
. (Join-Path (Split-Path -Parent $PSScriptRoot) "nhan-dien-tien-trinh.ps1")
$ev.process_rule = $CfpRuleVersion
$tRoots = @((Find-CfpRoots $table $CfpTemporalMatch).roots)
$ev.temporal_pids = @($tRoots | ForEach-Object { [int]$_.ProcessId })
Check "Đúng 1 Temporal đang chạy (server start-dev)" ($tRoots.Count -eq 1) ("tìm thấy " + $tRoots.Count + ": " + (($ev.temporal_pids) -join ", "))
if ($tRoots.Count -eq 1) {
    $t = $tRoots[0]
    $ev.live_temporal_pid = [int]$t.ProcessId; $ev.live_temporal_cmd = $t.CommandLine; $ev.live_temporal_exe = $t.ExecutablePath
    Check "PID Temporal như anh xác nhận ($ExpectTemporalPid)" ([int]$t.ProcessId -eq $ExpectTemporalPid) "đang là $($t.ProcessId) (khác thì Temporal đã khởi động lại, vẫn được nếu tệp DB đúng)" "info"
    $db = $null
    if ($t.CommandLine -match '--db-filename(?:=|\s+)(?:"([^"]+)"|(\S+))') { $db = if ($Matches[1]) { $Matches[1] } else { $Matches[2] } }
    $ev.db_from_cmd = $db
    Check "Dòng lệnh Temporal có --db-filename" ([bool]$db) $(if ($db) { $db } else { "không có: lịch sử chỉ trong bộ nhớ, KHÔNG được khởi động lại Temporal" })
    if ($db) {
        $rooted = [IO.Path]::IsPathRooted($db)
        Check "Đường dẫn --db-filename là đường dẫn đầy đủ" $rooted $(if ($rooted) { "có" } else { "tương đối, không chứng minh được là cùng tệp" })
        $same = $rooted -and ((Norm $db) -ieq (Norm $DbPath))
        $ev.db_same_file = [bool]$same
        Check "Temporal đang chạy dùng ĐÚNG tệp sẽ sao lưu" $same "đang chạy: $db • sẽ sao lưu: $DbPath"
    }
    $ev.live_port = if ($t.CommandLine -match '--port(?:=|\s+)"?(\d+)') { [int]$Matches[1] } else { 7233 }
    Check "Temporal chỉ nghe 127.0.0.1" ($t.CommandLine -match '--ip(?:=|\s+)"?127\.0\.0\.1') "theo dòng lệnh" "info"
}
$exists = Test-Path -LiteralPath $DbPath
Check "Tệp DB tồn tại" $exists $DbPath
if ($exists) { $fi = Get-Item -LiteralPath $DbPath; $ev.db_bytes = $fi.Length; $ev.db_last_write_utc = $fi.LastWriteTimeUtc.ToString("yyyy-MM-ddTHH:mm:ssZ")
    $ev.db_side_files = @(Get-ChildItem -LiteralPath (Split-Path -Parent $DbPath) -Filter ((Split-Path -Leaf $DbPath) + "*") | ForEach-Object { [ordered]@{ name = $_.Name; bytes = $_.Length } }) }
$w = @($table | Where-Object { $_.ProcessId -eq $ExpectWorkerPid })
$ev.worker_pid_alive = ($w.Count -eq 1)
Check "Worker PID $ExpectWorkerPid đang chạy" ($w.Count -eq 1) $(if ($w.Count) { "có" } else { "không thấy; runner sẽ tìm Worker theo dòng lệnh" }) "info"
$bad = @($ev.checks | Where-Object { -not $_.ok -and $_.part -ne "info" })
$ev.verdict = if ($bad.Count -eq 0) { "PASS" } else { "FAIL" }
if (-not $Out) { $Out = Join-Path (Split-Path -Parent $DbPath) ("precheck-" + (Get-Date).ToUniversalTime().AddHours(7).ToString("yyyyMMdd-HHmmss") + ".json") }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Out) | Out-Null
$ev | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $Out -Encoding UTF8
Write-Host "Kết luận đối chiếu DB: $($ev.verdict)"; Write-Host "Evidence: $Out"
Write-Host ("SHA256  : " + (Get-FileHash -LiteralPath $Out -Algorithm SHA256).Hash.ToLowerInvariant())
if ($ev.verdict -ne "PASS") { exit 1 } else { exit 0 }
