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
# v0.4.2 (sau lần chạy thật trên Lenovo 18/12 14:07): nhận diện Temporal đang chạy y như bước đối chiếu DB (chính tiến trình
#   temporal(.exe) server start-dev, không lấy vỏ lệnh có chữ start-dev), nhận -LiveTemporalPid từ bước đối chiếu; ghi mục cli
#   (phiên bản temporal, từng lệnh đã chạy, mã thoát, stdout/stderr đầu ra đã che email và chuỗi dài) để 87783 đọc nguyên nhân.
#   Đọc danh sách namespace bằng -o jsonl, không được thì -o json. Luật đọc số chung với 87788 r8.4 (LUAT_CHUNG_SO_WORKFLOW_87783 bản 3, 07:56Z):
#   "workflow count -o json": TOÀN BỘ stdout (bỏ BOM, khoảng trắng) phải là đúng 1 đối tượng JSON; "count" là số nguyên
#   không âm (có thể là chuỗi). Số 0: đối tượng KHÔNG có khóa count (CLI bỏ trường bằng 0) VÀ "workflow list -o json
#   --limit 1" thoát 0 với stdout là đúng một mảng JSON rỗng (ghi zero_confirmed); stdout rỗng = không đọc được.
#   Đối chiếu bắt buộc "workflow count" dạng chữ (reconcile_total của r8.1): mã 0, đúng 1 dòng "Total: N", N bằng số trên.
#   Lệch, thiếu, mã thoát khác 0, đầu ra lạ -> không đọc được -> null, PARTIAL/FAIL; không bao giờ tính là 0.
#   Tên namespace: chỉ ^[A-Za-z0-9][A-Za-z0-9._-]*\z (so phân biệt hoa thường); chỉ bỏ đúng "temporal-system" (-ceq);
#   "Temporal-System", "TEMPORAL-SYSTEM"... hoặc tên có ký tự khác -> không đọc được (không bỏ, không tính).
# Chạy: powershell -NoProfile -ExecutionPolicy Bypass -File backup-temporal-db.ps1
param(
    [string]$DbPath = "C:\Users\ai69\AppData\Local\CFP-HUB69\Temporal\temporal.db",
    [string]$BackupRoot = "C:\Users\ai69\AppData\Local\CFP-HUB69\backups",
    [string]$Python = "",
    [string]$TemporalExe = "",
    [string]$LiveAddress = "127.0.0.1:7233",
    [int]$TestPort = 7299,
    [int]$LiveTemporalPid = 0,
    [switch]$NoServeTest
)
$ErrorActionPreference = "Stop"
$stamp = (Get-Date).ToUniversalTime().AddHours(7).ToString("yyyyMMdd-HHmmss")
$ev = [ordered]@{ schema = "cfp-temporal-backup-restore/3"; script_version = "0.4.2"; t_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ"); t_utc7 = $stamp
    host = $env:COMPUTERNAME; db = $DbPath; checks = @(); verdict = $null; verdict_note = $null; gate_open = $false
    serve_test = [ordered]@{ required = $true; ran = $false; ok = $false; skipped_reason = $null; port = $TestPort; pid = $null; db_file = $null
        out_log = $null; err_log = $null; listening = $false
        live_readable = $false; restored_readable = $false; restored_ge_live = $false
        workflows_live = $null; workflows_restored = $null                       # tổng (số nguyên), dùng cho verify_restore_gate của 87788
        workflows_live_by_ns = $null; workflows_restored_by_ns = $null; workflows_live_after_by_ns = $null; count_errors = @(); native_stderr = @()
        temp_stopped = $null; live_unaffected = $null; zero_confirmed = @(); count_detail_live = $null; count_detail_restored = $null }
    live_temporal_pid = $null; live_temporal_pid_source = $null; live_temporal_candidates = @(); live_port_from_cmd = $null
    cli = [ordered]@{ temporal_exe = $null; version = $null; version_raw = @(); calls = @() } }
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
# Che dữ liệu riêng trước khi ghi vào Evidence công khai: email, chuỗi dài giống token (trừ mã băm hex 40/64), giá trị sau password/token/secret.
function Mask([string]$s) {
    if ($null -eq $s) { return $null }
    $s = [regex]::Replace($s, '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', '[email]')
    $s = [regex]::Replace($s, '\b[A-Za-z0-9_\-]{40,}\b', [Text.RegularExpressions.MatchEvaluator] { param($m) if ($m.Value -cmatch '^([0-9a-f]{40}|[0-9a-f]{64})$') { $m.Value } else { "[chuoi-dai-da-che]" } })
    $s = [regex]::Replace($s, '(?i)(password|passwd|token|secret|authorization|api[_-]?key)(["'']?\s*[=:]\s*)("[^"]*"|\S+)', '$1$2[da-che]')
    if ($s.Length -gt 400) { $s = $s.Substring(0, 400) + " …(cắt)" }
    return $s
}
function Invoke-Native($exe, [string[]]$argList, [string]$label = "") {
    $ErrorActionPreference = "Continue"
    $global:LASTEXITCODE = 0
    $t0 = Get-Date; $all = @(); $thrown = $null
    try { $all = @(& $exe @argList 2>&1) } catch { $thrown = $_.Exception.Message }
    $code = if ($thrown) { -1 } else { $LASTEXITCODE }
    $err = @($all | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" })
    if ($thrown) { $err += "không chạy được: $thrown" }
    $out = @($all | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" })
    # Chẩn đoán cho 87783: lệnh, mã thoát, thời gian, 20 dòng đầu stdout và stderr (đã che). Không quyết định đạt/không đạt.
    $script:ev.cli.calls += [ordered]@{ label = $label; exe = (Split-Path -Leaf "$exe"); args = (Mask ($argList -join " ")); exit_code = $code
        ms = [int]((Get-Date) - $t0).TotalMilliseconds; stdout_lines = $out.Count; stderr_lines = $err.Count
        stdout_head = @($out | Select-Object -First 20 | ForEach-Object { Mask $_ }); stderr_head = @($err | Select-Object -First 20 | ForEach-Object { Mask $_ }) }
    return [pscustomobject]@{ out = $out; err = $err; code = $code }
}
function Note-Stderr($what, $r) { if ($r.err.Count) { $script:ev.serve_test.native_stderr += [ordered]@{ call = $what; exit_code = $r.code; lines = @($r.err | Select-Object -First 5) } } }
function Run-Py($argList) {
    $r = Invoke-Native $Python (@("-I", (Join-Path $PSScriptRoot "cfp_sqlite_backup.py")) + @($argList)) "python $($argList[0])"
    Note-Stderr "python cfp_sqlite_backup.py $($argList[0])" $r
    if ($r.code -ne 0) { throw "python: $(($r.out + $r.err) -join ' ')" }
    return (($r.out | Where-Object { $_ -match '^\{' }) -join "") | ConvertFrom-Json
}
# Tên namespace từ đầu ra JSON: jsonl (mỗi dòng một đối tượng), mảng JSON, hoặc {"namespaces":[...]}. Không đọc được -> $null.
function Get-NsNames($lines) {
    $txt = ($lines -join "`n").Trim()
    if (-not $txt) { return $null }
    $objs = @()
    try { $j = $txt | ConvertFrom-Json; foreach ($x in $j) { $objs += $x } } catch {
        # jsonl: mỗi dòng không trống phải là một đối tượng JSON; dòng lạ -> không đọc được (không lặng lẽ bỏ qua).
        try { foreach ($l in $lines) { $lt = "$l".Trim([char[]]@([char]0xFEFF, [char]32, [char]9, [char]13)); if (-not $lt) { continue }; if ($lt -cnotmatch '^\{[\s\S]*\}\z') { return $null }; $objs += ($lt | ConvertFrom-Json) } } catch { return $null }
    }
    if ($objs.Count -eq 1 -and $objs[0].PSObject.Properties.Name -ccontains "namespaces") { $objs = @($objs[0].namespaces) }
    $names = @()
    foreach ($n in $objs) {
        $name = if ($n.namespaceInfo) { $n.namespaceInfo.name } else { $n.name }
        if (-not $name) { return $null }
        $names += "$name"
    }
    if ($names.Count -eq 0) { return $null }
    return ,$names
}
# Đếm Workflow từng namespace (chỉ bỏ đúng temporal-system, luật chung 87783 bản 3). Lệnh lỗi hoặc không có số -> ok=false, KHÔNG tính là 0.
# Luật đọc số (chung với 87788 r8.1): JSON toàn bộ stdout; 0 chỉ khi JSON không có count VÀ workflow list -o json ra đúng mảng rỗng.
function Strip-Out($lines) { $t = ($lines -join "`n"); if ($t.Length -gt 0 -and $t[0] -eq [char]0xFEFF) { $t = $t.Substring(1) }; return $t.Trim() }
function Count-Workflows($addr) {
    $res = [ordered]@{ ok = $false; by_ns = [ordered]@{}; total = $null; errors = @(); ns_format = $null; count_detail = [ordered]@{}; zero_confirmed = @() }
    try {
        $names = $null; $codes = @()
        foreach ($fmt in @("jsonl", "json")) {
            $nl = Invoke-Native $TemporalExe @("operator", "namespace", "list", "--address", $addr, "-o", $fmt) "namespace list $fmt ($addr)"
            Note-Stderr "temporal operator namespace list -o $fmt ($addr)" $nl
            $codes += "$fmt mã $($nl.code)"
            # Chỉ rơi về -o json khi -o jsonl thoát khác 0 (CLI cũ không có jsonl). jsonl thoát 0 mà đầu ra lạ -> không đọc được, không thử tiếp.
            if ($nl.code -eq 0) { $names = Get-NsNames $nl.out; if ($null -ne $names) { $res.ns_format = $fmt }; break }
        }
        if ($null -eq $names) { $res.errors += "namespace list ($addr) không đọc được: " + ($codes -join ", ") + $(if ($nl.code -eq 0) { " (thoát 0 nhưng đầu ra không phải danh sách JSON hợp lệ)" } else { "" }); return $res }
        # Luật chung 87783 bản 3, mục 2a: tên namespace chỉ gồm chữ ASCII, số, dấu chấm, gạch dưới, gạch ngang, bắt đầu bằng chữ hoặc số
        # (so -cmatch để tránh ký tự Unicode lọt qua khi so không phân biệt hoa thường; \z thay $ để chặn xuống dòng cuối). Tên khác -> không đọc được.
        # Chỉ bỏ đúng "temporal-system" (so -ceq). Tên chỉ khác ở chữ hoa (Temporal-System, TEMPORAL-SYSTEM...) -> không đọc được, không bỏ, không tính.
        $badNs = @($names | Where-Object { ("$_" -cnotmatch '^[A-Za-z0-9][A-Za-z0-9._-]*\z') -or (("$_" -ieq "temporal-system") -and ("$_" -cne "temporal-system")) })
        if ($badNs.Count) { $res.errors += "tên namespace ngoài danh sách trắng ký tự ($addr): " + (($badNs | ForEach-Object { Mask ("$_" -replace '[^\x21-\x7E]', '?') }) -join ", "); return $res }
        # v0.4.2.1 (87783 ghi chú m2): hai tên chỉ khác hoa thường (hoặc trùng hẳn) sẽ gộp làm một khóa by_ns -> không đọc được.
        $dupNs = @($names | Group-Object { "$_".ToLowerInvariant() } | Where-Object { @($_.Group).Count -gt 1 } | ForEach-Object { @($_.Group) -join "/" })
        if ($dupNs.Count) { $res.errors += "tên namespace trùng khi không phân biệt hoa thường ($addr): " + (($dupNs | ForEach-Object { Mask "$_" }) -join ", "); return $res }
        # start-dev luôn tạo namespace "default"; không thấy nghĩa là đọc sai máy chủ hoặc sai định dạng -> không đọc được.
        if (-not ($names -ccontains "default")) { $res.errors += "không thấy namespace default trong danh sách ($addr): " + ($names -join ", ") }
        foreach ($name in $names) {
            if ($name -ceq "temporal-system") { continue }
            # (a) JSON: toàn bộ stdout phải là đúng 1 đối tượng JSON (CLI in thụt lề nhiều dòng; bản cũ chỉ giữ dòng có "{").
            $wc = Invoke-Native $TemporalExe @("workflow", "count", "--address", $addr, "--namespace", $name, "-o", "json") "workflow count json $name ($addr)"
            Note-Stderr "temporal workflow count -o json $name ($addr)" $wc
            $jTxt = Strip-Out $wc.out
            $c = $null; if ($jTxt -cmatch '^\{[\s\S]*\}\z') { try { $c = $jTxt | ConvertFrom-Json } catch { $c = $null } }
            $isObj = $c -is [pscustomobject]
            # Chỉ nhận khóa "count" có thật (PowerShell cho mọi đối tượng thuộc tính .Count = 1). Số có thể là chuỗi (int64 của protojson).
            $hasCount = $isObj -and ($c.PSObject.Properties.Name -ccontains "count")
            $jv = if ($hasCount) { "$($c.PSObject.Properties['count'].Value)" } else { $null }
            $jState = if ($wc.code -ne 0) { "ma-thoat-$($wc.code)" } elseif (-not $isObj) { "khong-phai-1-doi-tuong-json" } elseif (-not $hasCount) { "khong-co-count" } elseif ($jv -cmatch '^[0-9]+\z') { "so" } else { "count-khong-phai-so-nguyen" }
            # (b) Xác nhận 0: workflow list -o json --limit 1 phải thoát 0 và stdout là đúng một mảng JSON rỗng ("[" rồi "]"). Rỗng = không đọc được.
            $lState = $null
            if ($jState -eq "khong-co-count") {
                $wl = Invoke-Native $TemporalExe @("workflow", "list", "--address", $addr, "--namespace", $name, "--limit", "1", "-o", "json") "workflow list --limit 1 $name ($addr)"
                Note-Stderr "temporal workflow list -o json --limit 1 $name ($addr)" $wl
                $lTxt = Strip-Out $wl.out
                $lState = if ($wl.code -ne 0) { "ma-thoat-$($wl.code)" } elseif (-not $lTxt) { "stdout-rong" } elseif ($lTxt -cmatch '^\[\s*\]\z') { "mang-rong" } elseif ($lTxt -cmatch '^\[[\s\S]*\]\z') { "co-workflow" } else { "khong-phai-mang-json" }
            }
            # (c) Đối chiếu chữ (bắt buộc): đúng 1 dòng "Total: N", mã 0, N phải khớp.
            $wt = Invoke-Native $TemporalExe @("workflow", "count", "--address", $addr, "--namespace", $name) "workflow count text $name ($addr)"
            Note-Stderr "temporal workflow count (chữ) $name ($addr)" $wt
            $tot = @($wt.out | Where-Object { "$_" -cmatch '^\s*Total:\s*[0-9]+\s*\z' })
            $tv = if ($wt.code -eq 0 -and $tot.Count -eq 1 -and "$($tot[0])" -cmatch '([0-9]+)') { $Matches[1] } else { $null }
            $tState = if ($wt.code -ne 0) { "ma-thoat-$($wt.code)" } elseif ($tot.Count -eq 0) { "khong-co-dong-Total" } elseif ($tot.Count -gt 1) { "co-$($tot.Count)-dong-Total" } else { "so" }
            $res.count_detail[$name] = [ordered]@{ json = $jState; json_value = $jv; list = $lState; text = $tState; text_value = $tv }
            $val = $null; $why = $null
            if ($jState -eq "so") { $val = [long]$jv }
            elseif ($jState -eq "khong-co-count" -and $lState -eq "mang-rong") { $val = [long]0 }
            elseif ($jState -eq "khong-co-count") { $why = "JSON không có count, workflow list: $lState" }
            else { $why = "JSON: $jState" }
            # reconcile_total (r8.1): lệnh chữ phải mã 0, đúng 1 dòng Total: N và N bằng số JSON; lệch, thiếu, mã khác 0 -> không đọc được.
            if ($null -ne $val -and $null -eq $tv) { $why = "lệnh chữ: $tState"; $val = $null }
            elseif ($null -ne $val -and [long]$tv -ne $val) { $why = "JSON $val khác chữ Total: $tv"; $val = $null }
            if ($null -ne $val) { $res.by_ns[$name] = $val; if ($val -eq 0) { $res.zero_confirmed += "$name ($addr)" }; continue }
            $res.errors += "workflow count $name ($addr) không đọc được số ($why" + $(if ($wc.err.Count) { "; stderr: " + (Mask $wc.err[0]) } else { "" }) + ")"
            $res.by_ns[$name] = $null
        }
        if ($res.by_ns.Count -eq 0) { $res.errors += "không có namespace nào ngoài temporal-system ($addr)" }
    } catch { $res.errors += "$addr`: $(Mask $_.Exception.Message)" }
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
# v0.4.2: cùng MỘT luật với bước đối chiếu DB, bước tạo cấu hình và Supervisor (nhan-dien-tien-trinh.ps1).
# Bản trước lấy tiến trình ĐẦU TIÊN có chữ "start-dev" ở bất kỳ đâu, nên có thể lấy nhầm vỏ lệnh (cmd/powershell) đã khởi chạy Temporal.
. (Join-Path $PSScriptRoot "nhan-dien-tien-trinh.ps1")
$loose = @($procs | Where-Object { $_.CommandLine -and $_.CommandLine -match 'start-dev' })
$roots = @((Find-CfpRoots $procs $CfpTemporalMatch).roots); $ev.process_rule = $CfpRuleVersion
$rid = @{}; foreach ($p in $roots) { $rid[[int]$p.ProcessId] = $true }
$ev.live_temporal_candidates = @($loose | ForEach-Object { [ordered]@{ pid = [int]$_.ProcessId; ppid = [int]$_.ParentProcessId; name = "$($_.Name)"; is_temporal_root = $rid.ContainsKey([int]$_.ProcessId) } })
$t = $null
if ($LiveTemporalPid -gt 0) {
    $t = @($roots | Where-Object { [int]$_.ProcessId -eq $LiveTemporalPid }) | Select-Object -First 1
    $ev.live_temporal_pid_source = "buoc-doi-chieu-db"
    Check "PID Temporal từ bước đối chiếu DB ($LiveTemporalPid) đúng là temporal server start-dev đang chạy" ([bool]$t) $(if ($t) { "PID $LiveTemporalPid" } else { "không khớp; ứng viên: " + (($ev.live_temporal_candidates | ForEach-Object { "$($_.pid)/$($_.name)" }) -join ", ") }) "partial"
} else {
    $ev.live_temporal_pid_source = "tu-tim"
    if ($roots.Count -eq 1) { $t = $roots[0] }
    Check "Đúng 1 Temporal đang chạy (temporal server start-dev)" ([bool]$t) ("tìm thấy " + $roots.Count + ": " + ((@($roots | ForEach-Object { $_.ProcessId })) -join ", ")) "partial"
}
if ($t) {
    $ev.live_temporal_pid = [int]$t.ProcessId; $ev.live_temporal_cmd = $t.CommandLine
    if (-not $TemporalExe) { $TemporalExe = $t.ExecutablePath }
    $ev.live_port_from_cmd = if ($t.CommandLine -match '--port(?:=|\s+)"?(\d+)') { [int]$Matches[1] } else { 7233 }
    $lp = if ($LiveAddress -match ':(\d+)$') { [int]$Matches[1] } else { $null }
    Check "Cổng đọc Workflow ($LiveAddress) là cổng của Temporal đang chạy" ($lp -eq $ev.live_port_from_cmd) "theo dòng lệnh: cổng $($ev.live_port_from_cmd)" "partial"
}
$ev.python = $Python; $ev.temporal_exe = $TemporalExe
$ev.cli.temporal_exe = $(if ($TemporalExe) { Split-Path -Leaf $TemporalExe } else { $null })
if ($TemporalExe -and (Test-Path -LiteralPath $TemporalExe)) {
    $vr = Invoke-Native $TemporalExe @("--version") "temporal --version"
    $ev.cli.version_raw = @(($vr.out + $vr.err) | Select-Object -First 5 | ForEach-Object { Mask $_ })
    $ev.cli.version = $(if ($vr.code -eq 0 -and $vr.out.Count) { Mask (("$($vr.out[0])").Trim()) } else { $null })
}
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
    $st.live_readable = $lb.ok; $st.workflows_live_by_ns = $lb.by_ns; $st.workflows_live = $lb.total; $st.count_errors += $lb.errors; $st.zero_confirmed += $lb.zero_confirmed; $st.count_detail_live = $lb.count_detail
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
                $st.restored_readable = $rc.ok; $st.workflows_restored_by_ns = $rc.by_ns; $st.workflows_restored = $rc.total; $st.count_errors += $rc.errors; $st.zero_confirmed += $rc.zero_confirmed; $st.count_detail_restored = $rc.count_detail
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
                Check "Xác định được PID Temporal đang chạy để chứng minh không bị ảnh hưởng" $false "không xác định được đúng 1 tiến trình temporal server start-dev" "partial"
            }
        }
    }
}
Finish
