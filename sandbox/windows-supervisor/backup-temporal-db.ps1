# CFP+ • Sao lưu temporal.db + kiểm thử khôi phục vào thư mục riêng • 6776 • SANDBOX
# BẮT BUỘC đạt trước khi thử khởi động lại Windows (chỉ đạo của Human Governance 18/12/2026).
# Không dừng, không khởi động lại Temporal/Worker đang chạy. Không ghi đè, không xoá tệp nào. Không đụng bản gốc:
#   1. Sao lưu: mở temporal.db CHỈ ĐỌC, dùng SQLite Online Backup API (an toàn khi Temporal đang ghi) -> backups\temporal\<giờ>\temporal.db
#   2. Khôi phục thử: chép bản sao sang restore-test\<giờ>\ (KHÔNG phải thư mục gốc), kiểm integrity_check và số dòng từng bảng.
#   3. Chạy thử (BẮT BUỘC cho cổng khởi động lại): mở một Temporal TẠM trên bản khôi phục, chỉ nghe 127.0.0.1:7299,
#      đếm Workflow từng namespace, so với Temporal đang chạy (chỉ đọc), rồi dừng ĐÚNG tiến trình tạm do script này mở.
#      Mọi chi tiết (cổng, PID, số Workflow, nhật ký, đã dừng chưa) ghi vào Evidence mục serve_test.
#   4. Ghi Evidence JSON + SHA256 và tệp LAST_RESTORE_TEST.json (test-recovery.ps1 -Scenario Reboot đọc tệp này).
# v0.3 (theo 87783): chỉ ra PASS và gate_open=true khi bước 3 đã CHẠY và ĐẠT. -NoServeTest chỉ để chẩn đoán:
#   kết quả là PARTIAL, gate_open=false, KHÔNG mở cổng thử khởi động lại.
# Chạy: powershell -NoProfile -ExecutionPolicy Bypass -File backup-temporal-db.ps1
param(
    [string]$DbPath = "C:\Users\ai69\AppData\Local\CFP-HUB69\Temporal\temporal.db",
    [string]$BackupRoot = "C:\Users\ai69\AppData\Local\CFP-HUB69\backups",
    [string]$Python = "",
    [string]$TemporalExe = "",
    [string]$LiveAddress = "127.0.0.1:7233",
    [int]$TestPort = 7299,
    [switch]$NoServeTest
)
$ErrorActionPreference = "Stop"
$stamp = (Get-Date).ToUniversalTime().AddHours(7).ToString("yyyyMMdd-HHmmss")
$ev = [ordered]@{ schema = "cfp-temporal-backup-restore/2"; script_version = "0.3.0"; t_utc7 = $stamp; host = $env:COMPUTERNAME; db = $DbPath; checks = @(); verdict = $null; gate_open = $false
    serve_test = [ordered]@{ required = $true; ran = $false; ok = $false; skipped_reason = $null; port = $TestPort; pid = $null; db_file = $null
        out_log = $null; err_log = $null; listening = $false; workflows_restored = $null; workflows_live = $null; temp_stopped = $null; live_unaffected = $null } }
function Check($name, [bool]$ok, $detail, [string]$part = "core") { $script:ev.checks += [ordered]@{ check = $name; part = $part; ok = $ok; detail = "$detail" }; Write-Host ("  [" + $(if ($ok) { "ĐẠT" } else { "CHƯA ĐẠT" }) + "] $name • $detail") }
function Finish {
    $st = $script:ev.serve_test
    $failCore = @($script:ev.checks | Where-Object { -not $_.ok -and $_.part -ne "serve_skip" }).Count
    $serveChecks = @($script:ev.checks | Where-Object { $_.part -eq "serve" })
    # Chạy thử chỉ ĐẠT khi: đã chạy, đủ 4 kiểm (mở được, đủ namespace, đọc được lịch sử, đã dừng tiến trình tạm), tất cả ĐẠT.
    $st.ok = [bool]($st.ran -and $serveChecks.Count -ge 4 -and @($serveChecks | Where-Object { -not $_.ok }).Count -eq 0 -and $st.temp_stopped -eq $true)
    $script:ev.verdict = if ($failCore -gt 0) { "FAIL" }
        elseif (-not $st.ok) { "PARTIAL (chưa chạy thử Temporal trên bản khôi phục) • KHÔNG mở cổng khởi động lại" }
        else { "PASS (tự kiểm, chờ 87783)" }
    $script:ev.gate_open = [bool]($script:ev.verdict -like "PASS*" -and $st.ok)
    $evDir = Join-Path $BackupRoot "evidence"; New-Item -ItemType Directory -Force -Path $evDir | Out-Null
    $f = Join-Path $evDir "backup-restore-$stamp.json"
    $script:ev | ConvertTo-Json -Depth 8 | Set-Content -Path $f -Encoding UTF8
    $sha = (Get-FileHash $f -Algorithm SHA256).Hash
    [ordered]@{ schema = "cfp-last-restore-test/2"; t_utc7 = $stamp; verdict = $script:ev.verdict; serve_test_ok = $script:ev.serve_test.ok; gate_open = $script:ev.gate_open
        evidence = $f; sha256 = $sha; backup = $script:ev.backup_file } | ConvertTo-Json | Set-Content -Path (Join-Path $BackupRoot "LAST_RESTORE_TEST.json") -Encoding UTF8
    Write-Host "Kết luận: $($script:ev.verdict)"
    Write-Host ("Cổng thử khởi động lại: " + $(if ($script:ev.gate_open) { "MỞ (vẫn chờ 87783 xác nhận Evidence)" } else { "ĐÓNG" }))
    Write-Host "Evidence: $f"
    Write-Host "SHA256  : $sha"
}
function Run-Py($argList) {
    $out = & $Python -I (Join-Path $PSScriptRoot "cfp_sqlite_backup.py") @argList 2>&1
    if ($LASTEXITCODE -ne 0) { throw "python: $($out -join ' ')" }
    return (($out | Where-Object { $_ -match '^\{' }) -join "") | ConvertFrom-Json
}

# 0. Chuẩn bị: tìm python (của Worker đang chạy) và temporal.exe (của Temporal đang chạy) chỉ bằng cách đọc dòng lệnh
$procs = @(Get-CimInstance Win32_Process)
if (-not $Python) {
    $py = @($procs | Where-Object { $_.Name -match '^python' -and $_.ExecutablePath })
    $w = @($py | Where-Object { $_.CommandLine -match 'worker' }) + $py | Select-Object -First 1
    $Python = if ($w) { $w.ExecutablePath } else { "python" }
}
if (-not $TemporalExe) {
    $t = $procs | Where-Object { $_.CommandLine -match 'start-dev' -and $_.ExecutablePath } | Select-Object -First 1
    if ($t) { $TemporalExe = $t.ExecutablePath; $ev.live_temporal_pid = $t.ProcessId; $ev.live_temporal_cmd = $t.CommandLine }
}
$ev.python = $Python; $ev.temporal_exe = $TemporalExe
Check "Có tệp cơ sở dữ liệu" (Test-Path -LiteralPath $DbPath) $DbPath
if (-not (Test-Path -LiteralPath $DbPath)) { Finish; exit 1 }
$size = (Get-Item -LiteralPath $DbPath).Length
foreach ($x in @("$DbPath-wal")) { if (Test-Path -LiteralPath $x) { $size += (Get-Item -LiteralPath $x).Length } }
$drive = Get-PSDrive -Name ([IO.Path]::GetPathRoot($BackupRoot).Substring(0, 1))
Check "Đủ chỗ trống (cần gấp 3 dung lượng DB)" ($drive.Free -gt 3 * $size) ("DB {0:N0} MB, trống {1:N0} MB" -f ($size / 1MB), ($drive.Free / 1MB))
if ($drive.Free -le 3 * $size) { Finish; exit 1 }

# 1. Sao lưu
$bdir = Join-Path $BackupRoot "temporal\$stamp"; New-Item -ItemType Directory -Force -Path $bdir | Out-Null
$bfile = Join-Path $bdir "temporal.db"
try {
    $b = Run-Py @("backup", $DbPath, $bfile)
    $ev.backup = $b; $ev.backup_file = $bfile; $ev.backup_sha256 = (Get-FileHash -LiteralPath $bfile -Algorithm SHA256).Hash
    Check "Sao lưu trực tuyến, bản sao toàn vẹn" ($b.integrity -eq "ok") "integrity=$($b.integrity), $($b.bytes) byte, journal=$($b.journal_mode), $($b.seconds) giây"
} catch { Check "Sao lưu trực tuyến" $false $_.Exception.Message; Finish; exit 1 }

# 2. Khôi phục thử vào thư mục riêng
$rdir = Join-Path $BackupRoot "restore-test\$stamp"; New-Item -ItemType Directory -Force -Path $rdir | Out-Null
$rfile = Join-Path $rdir "temporal.db"
if ((Resolve-Path -LiteralPath $rdir).Path -eq (Split-Path -Parent (Resolve-Path -LiteralPath $DbPath).Path)) { throw "Thư mục khôi phục trùng thư mục gốc; dừng." }
Copy-Item -LiteralPath $bfile -Destination $rfile
if ((Test-Path -LiteralPath "$bfile-wal") -and (Get-Item -LiteralPath "$bfile-wal").Length -gt 0) { Copy-Item -LiteralPath "$bfile-wal" -Destination "$rfile-wal" }
$r = Run-Py @("verify", $rfile)
$ev.restore = $r; $ev.restore_dir = $rdir
Check "Bản khôi phục toàn vẹn" ($r.integrity -eq "ok") "integrity=$($r.integrity)"
$srcT = @($b.source_counts_at_backup.PSObject.Properties | ForEach-Object { $_.Name })
$resT = @($r.tables.PSObject.Properties | ForEach-Object { $_.Name })
$diff = @(Compare-Object $srcT $resT)
Check "Đủ các bảng như bản gốc" ($diff.Count -eq 0) "$($resT.Count) bảng"
$mismatch = @($srcT | Where-Object { "$($b.source_counts_at_backup.$_)" -ne "$($r.tables.$_)" })
Check "Số dòng từng bảng khớp thời điểm sao lưu" ($mismatch.Count -eq 0) $(if ($mismatch.Count) { "lệch: " + ($mismatch -join ", ") } else { "khớp " + $srcT.Count + " bảng" })

# 3. Chạy thử Temporal tạm trên bản khôi phục (không đụng Temporal đang chạy)
function Count-Workflows($addr) {
    $res = [ordered]@{}
    $ns = @(& $TemporalExe operator namespace list --address $addr -o jsonl 2>$null | Where-Object { $_ -match '^\s*\{' } | ForEach-Object { $_ | ConvertFrom-Json })
    foreach ($n in $ns) {
        $name = if ($n.namespaceInfo) { $n.namespaceInfo.name } else { $n.name }
        if (-not $name -or $name -eq "temporal-system") { continue }
        $c = & $TemporalExe workflow count --address $addr --namespace $name -o json 2>$null | Out-String | ConvertFrom-Json
        $res[$name] = [long]$c.count
    }
    return $res
}
$st = $ev.serve_test; $st.db_file = $rfile
if ($NoServeTest) { $st.skipped_reason = "-NoServeTest (chỉ chẩn đoán)"; Check "Chạy thử Temporal trên bản khôi phục (bắt buộc cho cổng khởi động lại)" $false "bỏ qua bằng -NoServeTest" "serve_skip" }
elseif (-not $TemporalExe -or -not (Test-Path -LiteralPath $TemporalExe)) { $st.skipped_reason = "không tìm thấy temporal.exe"; Check "Chạy thử Temporal trên bản khôi phục" $false "không tìm thấy temporal.exe; thêm -TemporalExe <đường dẫn>" }
else {
    $busy = $false; try { $cl = New-Object Net.Sockets.TcpClient; $busy = $cl.ConnectAsync("127.0.0.1", $TestPort).Wait(1000); $cl.Close() } catch {}
    if ($busy) { $st.skipped_reason = "cổng $TestPort bận"; Check "Cổng thử $TestPort còn trống" $false "đang bận; chọn -TestPort khác" }
    else {
        $tp = $null
        $st.out_log = Join-Path $rdir "serve.out.log"; $st.err_log = Join-Path $rdir "serve.err.log"
        try {
            $tp = Start-Process -FilePath $TemporalExe -ArgumentList @("server", "start-dev", "--db-filename", "`"$rfile`"", "--ip", "127.0.0.1", "--port", "$TestPort", "--headless") `
                -WorkingDirectory $rdir -WindowStyle Hidden -PassThru -RedirectStandardOutput $st.out_log -RedirectStandardError $st.err_log
            $st.ran = $true; $st.pid = $tp.Id
            $up = $false
            for ($i = 0; $i -lt 60 -and -not $up; $i++) { Start-Sleep -Seconds 2; if ($tp.HasExited) { break }; try { $cl = New-Object Net.Sockets.TcpClient; $up = $cl.ConnectAsync("127.0.0.1", $TestPort).Wait(1000); $cl.Close() } catch {} }
            $st.listening = $up
            Check "Temporal tạm mở được bản khôi phục" $up $(if ($up) { "PID $($tp.Id), cổng $TestPort" } else { "không nghe cổng $TestPort; xem $($st.err_log)" }) "serve"
            if ($up) {
                Start-Sleep -Seconds 5
                $restored = Count-Workflows "127.0.0.1:$TestPort"
                $live = Count-Workflows $LiveAddress
                $st.workflows_restored = $restored; $st.workflows_live = $live
                $lost = @($live.Keys | Where-Object { -not $restored.Contains($_) })
                $total = 0; foreach ($k in $restored.Keys) { $total += $restored[$k] }
                Check "Namespace trên bản khôi phục đủ như bản đang chạy" ($restored.Count -gt 0 -and $lost.Count -eq 0) $(if ($lost.Count) { "thiếu: " + ($lost -join ", ") } elseif ($restored.Count -eq 0) { "không đọc được namespace nào" } else { ($restored.Keys -join ", ") }) "serve"
                Check "Lịch sử Workflow đọc được từ bản khôi phục" ($total -gt 0 -or (@($live.Values | Where-Object { $_ -gt 0 }).Count -eq 0)) ("khôi phục: " + (($restored.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join ", ") + " • đang chạy: " + (($live.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join ", ")) "serve"
            }
        } catch { Check "Chạy thử Temporal trên bản khôi phục" $false $_.Exception.Message "serve" }
        finally {
            if ($tp) {
                if (-not $tp.HasExited) {
                    $me = Get-CimInstance Win32_Process -Filter "ProcessId=$($tp.Id)"
                    if ($me -and $me.CommandLine -match [regex]::Escape($rfile)) { Stop-Process -Id $tp.Id -Force }   # chỉ Temporal tạm của bản khôi phục
                    Start-Sleep -Seconds 2
                }
                $st.temp_stopped = [bool]$tp.HasExited
                Check "Đã dừng Temporal tạm (chỉ PID do script mở)" $st.temp_stopped "PID $($tp.Id)" "serve"
            }
            if ($ev.live_temporal_pid) {
                $still = @(Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -eq $ev.live_temporal_pid })
                $st.live_unaffected = ($still.Count -eq 1)
                Check "Temporal đang chạy không bị ảnh hưởng" $st.live_unaffected "PID $($ev.live_temporal_pid)"
            }
        }
    }
}
Finish
