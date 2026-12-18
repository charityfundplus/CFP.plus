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
# v0.4 (theo 87783): đếm Workflow của Temporal đang chạy NGAY TRƯỚC khi sao lưu, rồi so với bản khôi phục từng namespace.
#   Không đọc được số đang chạy -> PARTIAL (cổng đóng). Không đọc được số trên bản khôi phục, thiếu namespace,
#   hoặc bản khôi phục ít Workflow hơn -> FAIL. Lệnh đếm lỗi không bao giờ bị tính là 0.
#   verdict chỉ là PASS / PARTIAL / FAIL (lời giải thích ở verdict_note); có t_utc dạng ISO cho lõi cfp_selfops.py (87788 r6).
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
$ev = [ordered]@{ schema = "cfp-temporal-backup-restore/3"; script_version = "0.4.1"; t_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ"); t_utc7 = $stamp
    host = $env:COMPUTERNAME; db = $DbPath; checks = @(); verdict = $null; verdict_note = $null; gate_open = $false
    serve_test = [ordered]@{ required = $true; ran = $false; ok = $false; skipped_reason = $null; port = $TestPort; pid = $null; db_file = $null
        out_log = $null; err_log = $null; listening = $false
        live_readable = $false; restored_readable = $false; restored_ge_live = $false
        workflows_live = $null; workflows_restored = $null                       # tổng (số nguyên), dùng cho verify_restore_gate của 87788
        workflows_live_by_ns = $null; workflows_restored_by_ns = $null; workflows_live_after_by_ns = $null; count_errors = @(); native_stderr = @()
        temp_stopped = $null; live_unaffected = $null } }
# part: core / serve = chưa đạt thì FAIL; partial = chưa đạt thì PARTIAL (cổng đóng, không phải lỗi dữ liệu).
function Check($name, [bool]$ok, $detail, [string]$part = "core") { $script:ev.checks += [ordered]@{ check = $name; part = $part; ok = $ok; detail = "$detail" }; Write-Host ("  [" + $(if ($ok) { "ĐẠT" } else { "CHƯA ĐẠT" }) + "] $name • $detail") }
function Finish {
    $st = $script:ev.serve_test
    $failHard = @($script:ev.checks | Where-Object { -not $_.ok -and $_.part -ne "partial" }).Count
    # Chạy thử chỉ ĐẠT khi từng điều kiện đều đúng (không đếm số kiểm, để thiếu một kiểm là không lọt).
    $st.ok = [bool]($st.ran -eq $true -and $st.listening -eq $true -and $st.live_readable -eq $true -and $st.restored_readable -eq $true -and
        $st.restored_ge_live -eq $true -and $st.temp_stopped -eq $true -and $st.live_unaffected -eq $true)
    if ($failHard -gt 0) { $script:ev.verdict = "FAIL"; $script:ev.verdict_note = "có kiểm CHƯA ĐẠT • cổng khởi động lại đóng" }
    elseif (-not $st.ok) { $script:ev.verdict = "PARTIAL"; $script:ev.verdict_note = "chưa đủ điều kiện chạy thử Temporal trên bản khôi phục (" + $(if ($st.skipped_reason) { $st.skipped_reason } else { "xem các kiểm partial" }) + ") • KHÔNG mở cổng khởi động lại" }
    else { $script:ev.verdict = "PASS"; $script:ev.verdict_note = "tự kiểm, chờ 87783 xác nhận" }
    $script:ev.gate_open = [bool]($script:ev.verdict -eq "PASS" -and $st.ok)
    $evDir = Join-Path $BackupRoot "evidence"; New-Item -ItemType Directory -Force -Path $evDir | Out-Null
    $f = Join-Path $evDir "backup-restore-$stamp.json"
    $script:ev | ConvertTo-Json -Depth 8 | Set-Content -Path $f -Encoding UTF8
    $sha = (Get-FileHash $f -Algorithm SHA256).Hash.ToLowerInvariant()   # chữ thường, như sha256sum
    [ordered]@{ schema = "cfp-last-restore-test/3"; t_utc = $script:ev.t_utc; t_utc7 = $stamp; verdict = $script:ev.verdict; verdict_note = $script:ev.verdict_note; serve_test_ok = $script:ev.serve_test.ok; gate_open = $script:ev.gate_open
        evidence = $f; sha256 = $sha; backup = $script:ev.backup_file } | ConvertTo-Json | Set-Content -Path (Join-Path $BackupRoot "LAST_RESTORE_TEST.json") -Encoding UTF8
    Write-Host "Kết luận: $($script:ev.verdict) • $($script:ev.verdict_note)"
    Write-Host ("Cổng thử khởi động lại: " + $(if ($script:ev.gate_open) { "MỞ (vẫn chờ 87783 xác nhận Evidence)" } else { "ĐÓNG" }))
    Write-Host "Evidence: $f"
    Write-Host "SHA256  : $sha"
}
# Gọi chương trình ngoài mà không để dòng stderr thành lỗi dừng (Windows PowerShell 5.1 + "Stop" coi mỗi dòng stderr qua 2>&1 là lỗi).
# Trả về stdout, stderr và mã thoát riêng; việc đạt/không đạt chỉ xét mã thoát và nội dung stdout, như trước.
function Invoke-Native($exe, [string[]]$argList) {
    $ErrorActionPreference = "Continue"
    $global:LASTEXITCODE = 0
    $all = @(& $exe @argList 2>&1)
    $code = $LASTEXITCODE
    $err = @($all | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" })
    $out = @($all | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" })
    return [pscustomobject]@{ out = $out; err = $err; code = $code }
}
function Note-Stderr($what, $r) { if ($r.err.Count) { $script:ev.serve_test.native_stderr += [ordered]@{ call = $what; exit_code = $r.code; lines = @($r.err | Select-Object -First 5) } } }
function Run-Py($argList) {
    $r = Invoke-Native $Python (@("-I", (Join-Path $PSScriptRoot "cfp_sqlite_backup.py")) + @($argList))
    Note-Stderr "python cfp_sqlite_backup.py $($argList[0])" $r
    if ($r.code -ne 0) { throw "python: $(($r.out + $r.err) -join ' ')" }
    return (($r.out | Where-Object { $_ -match '^\{' }) -join "") | ConvertFrom-Json
}
# Đếm Workflow từng namespace (bỏ temporal-system). Lệnh lỗi hoặc không có số -> ok=false, KHÔNG tính là 0.
function Count-Workflows($addr) {
    $res = [ordered]@{ ok = $false; by_ns = [ordered]@{}; total = $null; errors = @() }
    try {
        $nl = Invoke-Native $TemporalExe @("operator", "namespace", "list", "--address", $addr, "-o", "jsonl")
        Note-Stderr "temporal operator namespace list ($addr)" $nl
        if ($nl.code -ne 0) { $res.errors += "namespace list ($addr) mã $($nl.code)"; return $res }
        $ns = @($nl.out | Where-Object { "$_" -match '^\s*\{' } | ForEach-Object { "$_" | ConvertFrom-Json })
        foreach ($n in $ns) {
            $name = if ($n.namespaceInfo) { $n.namespaceInfo.name } else { $n.name }
            if (-not $name -or $name -eq "temporal-system") { continue }
            $wc = Invoke-Native $TemporalExe @("workflow", "count", "--address", $addr, "--namespace", $name, "-o", "json")
            Note-Stderr "temporal workflow count $name ($addr)" $wc
            $out = $wc.out; $code = $wc.code
            $c = $null; try { $c = ($out | Where-Object { "$_" -match '\{' } | Out-String) | ConvertFrom-Json } catch {}
            # Chỉ nhận trường "count" có thật trong JSON (PowerShell tự cho mọi đối tượng thuộc tính .Count = 1).
            $hasCount = $c -and ($c.PSObject.Properties.Name -ccontains "count")
            if ($code -ne 0 -or -not $hasCount -or "$($c.PSObject.Properties['count'].Value)" -notmatch '^\d+$') { $res.errors += "workflow count $name ($addr) không đọc được số"; $res.by_ns[$name] = $null; continue }
            $res.by_ns[$name] = [long]$c.PSObject.Properties['count'].Value
        }
        if ($res.by_ns.Count -eq 0) { $res.errors += "không có namespace nào ($addr)" }
    } catch { $res.errors += "$addr`: $($_.Exception.Message)" }
    $vals = @($res.by_ns.Values)
    $res.ok = ($res.by_ns.Count -gt 0 -and $res.errors.Count -eq 0 -and @($vals | Where-Object { $null -eq $_ }).Count -eq 0)
    if ($res.ok) { $t = [long]0; foreach ($v in $vals) { $t += $v }; $res.total = $t }
    return $res
}

# 0. Chuẩn bị: tìm python (của Worker đang chạy) và temporal.exe (của Temporal đang chạy) chỉ bằng cách đọc dòng lệnh
$procs = @(Get-CimInstance Win32_Process)
if (-not $Python) {
    $py = @($procs | Where-Object { $_.Name -match '^python' -and $_.ExecutablePath })
    $w = @($py | Where-Object { $_.CommandLine -match 'worker' }) + $py | Select-Object -First 1
    $Python = if ($w) { $w.ExecutablePath } else { "python" }
}
# PID Temporal đang chạy luôn được tìm (kể cả khi đã truyền -TemporalExe), để chứng minh nó không bị ảnh hưởng.
$t = $procs | Where-Object { $_.CommandLine -match 'start-dev' -and $_.ExecutablePath } | Select-Object -First 1
if ($t) { $ev.live_temporal_pid = $t.ProcessId; $ev.live_temporal_cmd = $t.CommandLine; if (-not $TemporalExe) { $TemporalExe = $t.ExecutablePath } }
$ev.python = $Python; $ev.temporal_exe = $TemporalExe
Check "Có tệp cơ sở dữ liệu" (Test-Path -LiteralPath $DbPath) $DbPath
if (-not (Test-Path -LiteralPath $DbPath)) { Finish; exit 1 }
$size = (Get-Item -LiteralPath $DbPath).Length
foreach ($x in @("$DbPath-wal")) { if (Test-Path -LiteralPath $x) { $size += (Get-Item -LiteralPath $x).Length } }
$drive = Get-PSDrive -Name ([IO.Path]::GetPathRoot($BackupRoot).Substring(0, 1))
Check "Đủ chỗ trống (cần gấp 3 dung lượng DB)" ($drive.Free -gt 3 * $size) ("DB {0:N0} MB, trống {1:N0} MB" -f ($size / 1MB), ($drive.Free / 1MB))
if ($drive.Free -le 3 * $size) { Finish; exit 1 }

# 0b. Đếm Workflow của Temporal đang chạy NGAY TRƯỚC sao lưu (chỉ đọc). Mọi Workflow có lúc này phải có trên bản khôi phục.
$st = $ev.serve_test
if (-not $NoServeTest -and $TemporalExe -and (Test-Path -LiteralPath $TemporalExe)) {
    $lb = Count-Workflows $LiveAddress
    $st.live_readable = $lb.ok; $st.workflows_live_by_ns = $lb.by_ns; $st.workflows_live = $lb.total; $st.count_errors += $lb.errors
    Check "Đọc được số Workflow của Temporal đang chạy (trước sao lưu)" $lb.ok $(if ($lb.ok) { (($lb.by_ns.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join ", ") } else { "không đọc được: " + ($lb.errors -join "; ") + " • cổng giữ đóng" }) "partial"
}

# 1. Sao lưu
$bdir = Join-Path $BackupRoot "temporal\$stamp"; New-Item -ItemType Directory -Force -Path $bdir | Out-Null
$bfile = Join-Path $bdir "temporal.db"
try {
    $b = Run-Py @("backup", $DbPath, $bfile)
    $ev.backup = $b; $ev.backup_file = $bfile; $ev.backup_sha256 = (Get-FileHash -LiteralPath $bfile -Algorithm SHA256).Hash.ToLowerInvariant()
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
$st.db_file = $rfile
if ($NoServeTest) { $st.skipped_reason = "-NoServeTest (chỉ chẩn đoán)"; Check "Chạy thử Temporal trên bản khôi phục (bắt buộc cho cổng khởi động lại)" $false "bỏ qua bằng -NoServeTest" "partial" }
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
                $rc = Count-Workflows "127.0.0.1:$TestPort"
                $st.restored_readable = $rc.ok; $st.workflows_restored_by_ns = $rc.by_ns; $st.workflows_restored = $rc.total; $st.count_errors += $rc.errors
                Check "Đọc được số Workflow trên bản khôi phục" $rc.ok $(if ($rc.ok) { (($rc.by_ns.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join ", ") } else { "không đọc được: " + ($rc.errors -join "; ") }) "serve"
                if ($rc.ok -and $st.live_readable) {
                    $bad = @()
                    foreach ($k in $st.workflows_live_by_ns.Keys) {
                        if (-not $rc.by_ns.Contains($k)) { $bad += "$k thiếu" }
                        elseif ($rc.by_ns[$k] -lt $st.workflows_live_by_ns[$k]) { $bad += "$k khôi phục $($rc.by_ns[$k]) < đang chạy $($st.workflows_live_by_ns[$k])" }
                    }
                    $st.restored_ge_live = ($bad.Count -eq 0)
                    Check "Bản khôi phục đủ namespace và không ít Workflow hơn Temporal đang chạy lúc sao lưu" $st.restored_ge_live $(if ($bad.Count) { $bad -join "; " } else { "tổng khôi phục $($rc.total) ≥ đang chạy $($st.workflows_live)" }) "serve"
                }
                $la = Count-Workflows $LiveAddress   # chỉ để tham khảo: Workflow mới sau lúc sao lưu không có trên bản sao là bình thường
                $st.workflows_live_after_by_ns = $la.by_ns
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
            } else {
                Check "Xác định được PID Temporal đang chạy để chứng minh không bị ảnh hưởng" $false "không tìm thấy tiến trình 'start-dev'" "partial"
            }
        }
    }
}
Finish
