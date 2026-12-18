# CFP+ • Chạy một lệnh trên Lenovo: đối chiếu DB → chẩn đoán → cấu hình → sao lưu + khôi phục thử → Observe → trạng thái
# 6776 • v0.4.2.2 (bản vá 0013) • SANDBOX. Dành cho người hoặc Codex/Claude Code ngồi ở máy Lenovo.
# KHÔNG: dừng Worker hay Temporal, khởi động lại Windows, đăng ký Task Scheduler, chuyển Enforce, đẩy gì lên mạng.
# Sao lưu luôn có bước chạy thử Temporal tạm trên bản khôi phục (không có tùy chọn bỏ qua).
# Kết quả: <Root>\giao-lenovo-evidence\<giờ UTC+7>\cong-khai (để 87783 đọc) và \rieng (chỉ giữ trên máy).
param(
    [string]$Root = "C:\Users\ai69\AppData\Local\CFP-HUB69",
    [string]$DbPath = "",
    [string]$Python = "",
    [int]$TemporalPid = 13168,
    [int]$WorkerPid = 43948,
    [string]$LiveAddress = "",   # trống: lấy cổng từ dòng lệnh Temporal đang chạy (bước 1), không có --port thì 7233
    [string]$Commit = "",
    [switch]$DungCauHinhMoi,  # giữ để tương thích lệnh cũ; từ v0.4.2.1 đây là MẶC ĐỊNH (không cần ghi)
    [switch]$GiuCauHinhCu     # chỉ khi muốn giữ supervisor.json có sẵn: dùng nó nếu kiểm lại ĐẠT, sai thì không chạy Observe
)
$ErrorActionPreference = "Continue"
$RunnerVersion = "0.4.2.2"
$RunStartUtc = (Get-Date).ToUniversalTime(); $RunStartUtc = $RunStartUtc.AddTicks(-($RunStartUtc.Ticks % [TimeSpan]::TicksPerSecond))   # làm tròn xuống giây, như t_utc của Evidence
$Sup = Split-Path -Parent $PSScriptRoot
if (-not $DbPath) { $DbPath = Join-Path $Root "Temporal\temporal.db" }
$BackupRoot = Join-Path $Root "backups"
$stamp = (Get-Date).ToUniversalTime().AddHours(7).ToString("yyyyMMdd-HHmmss")
$OutDir = Join-Path $Root "giao-lenovo-evidence\$stamp"
$Pub = Join-Path $OutDir "cong-khai"; $Prv = Join-Path $OutDir "rieng"
New-Item -ItemType Directory -Force -Path $Pub, $Prv | Out-Null
try { Start-Transcript -LiteralPath (Join-Path $Prv "transcript.txt") -Force | Out-Null } catch {}

$sum = [ordered]@{ schema = "cfp-lenovo-handoff-run/1"; runner_version = $RunnerVersion; package_commit = $Commit
    t_utc_start = $RunStartUtc.ToString("yyyy-MM-ddTHH:mm:ssZ"); stamp_utc7 = $stamp; host = $env:COMPUTERNAME
    ps_version = "$($PSVersionTable.PSVersion)"; ps_edition = "$($PSVersionTable.PSEdition)"; mode = "Observe"
    db_path = $DbPath; steps = @(); notes = @() }
function Hdr($t) { Write-Host ""; Write-Host "==== $t ====" }
function Step($name, [scriptblock]$body) {
    Hdr $name
    $log = Join-Path $Prv (($name -replace '[^\w\-]', '_') + ".log")
    $t0 = Get-Date; $code = $null; $err = $null
    try { $global:LASTEXITCODE = 0; & $body *>&1 | Tee-Object -LiteralPath $log | Out-Host; $code = $global:LASTEXITCODE }
    catch { $err = $_.Exception.Message; Write-Host "  LỖI: $err" }
    $rec = [ordered]@{ step = $name; exit_code = $code; error = $err; seconds = [int]((Get-Date) - $t0).TotalSeconds; log = (Split-Path -Leaf $log) }
    $script:sum.steps += $rec
    return $rec
}
. (Join-Path $Sup "nhan-dien-tien-trinh.ps1")   # MỘT luật nhận diện cho mọi bước (v0.4.2)
function Roots($pattern) { return @((Find-CfpRoots @(Get-CimInstance Win32_Process) $pattern).roots) }
function Alive($id) { return [bool](@(Get-CimInstance Win32_Process -Filter "ProcessId=$([int]$id)").Count) }
function ReadJson($p) { if ($p -and (Test-Path -LiteralPath $p)) { try { return Get-Content -Raw -Encoding UTF8 -LiteralPath $p | ConvertFrom-Json } catch { return $null } }; return $null }

# 1. Đối chiếu Temporal đang chạy dùng đúng tệp DB (lưu ý 3 của 87783)
$preFile = Join-Path $Pub "precheck.json"
Step "1-doi-chieu-db" { & (Join-Path $PSScriptRoot "kiem-db-dang-chay.ps1") -DbPath $DbPath -ExpectTemporalPid $TemporalPid -ExpectWorkerPid $WorkerPid -Out $preFile } | Out-Null
$pre = ReadJson $preFile
$sum.precheck_verdict = if ($pre) { $pre.verdict } else { "KHÔNG CÓ" }
$livePid = if ($pre -and $pre.live_temporal_pid) { [int]$pre.live_temporal_pid } else { $null }
# Worker: PID anh xác nhận nếu còn chạy; không thì tìm 1 tiến trình python gốc có 'worker' trong dòng lệnh
$wPid = if (Alive $WorkerPid) { $WorkerPid } else { $c = @(Roots ($CfpPythonPrefix + '.*worker')); if ($c.Count -eq 1) { [int]$c[0].ProcessId } else { $null } }
$sum.pids_before = [ordered]@{ temporal = $livePid; worker = $wPid }
# Địa chỉ đọc Workflow của Temporal đang chạy: theo dòng lệnh của chính tiến trình đó (bước 1), không đoán.
if ($LiveAddress) { $sum.live_address_source = "tham-so" }
elseif ($pre -and $pre.live_temporal_cmd) {
    $lc = [string]$pre.live_temporal_cmd
    $lport = if ($lc -match '--port(?:=|\s+)"?(\d+)') { $Matches[1] } else { "7233" }
    $lip = if ($lc -match '--ip(?:=|\s+)"?([0-9.]+)') { $Matches[1] } else { "127.0.0.1" }
    if ($lip -eq "0.0.0.0") { $lip = "127.0.0.1" }
    $LiveAddress = "$($lip):$lport"; $sum.live_address_source = "dong-lenh-temporal"
} else { $LiveAddress = "127.0.0.1:7233"; $sum.live_address_source = "mac-dinh" }
$sum.live_address = $LiveAddress
if (-not $wPid) { $sum.notes += "Không xác định được đúng 1 Worker: bỏ bước tạo cấu hình và Observe." }

# 2. Chẩn đoán (chỉ đọc; xuất XML tác vụ vào phần riêng)
Step "2-chan-doan" { & (Join-Path $Sup "diagnose.ps1") -Out (Join-Path $Prv "diagnose") } | Out-Null

# 3. Cấu hình supervisor.json từ PID đang chạy (không ghi đè tệp có sẵn)
# v0.4.2 (87783): bước 5–6 chỉ chạy bằng cấu hình đã kiểm ĐẠT trong CHÍNH lần chạy này, bằng CÙNG hàm Test-CfpRule.
# Có supervisor.json sẵn: bước 3 ghi bản nháp, rồi kiểm lại tệp có sẵn bằng cùng hàm; tệp có sẵn sai thì không Observe.
$cfgFile = Join-Path $Sup "supervisor.json"; $draftFile = Join-Path $Sup "supervisor.draft.json"
$hadCfg = Test-Path -LiteralPath $cfgFile
if ($livePid -and $wPid) {
    $selfFile = Join-Path $Pub "buoc-3-tu-kiem.json"
    $r3 = Step "3-tao-cau-hinh" { & (Join-Path $Sup "discover-config.ps1") -TemporalPid $livePid -WorkerPid $wPid -StateDir (Join-Path $Root "supervisor\state") -BackupDir $BackupRoot -Out $cfgFile -CheckOut $selfFile }
    $sc = ReadJson $selfFile
    $sum.step3 = [ordered]@{ ok = [bool]($sc -and $sc.ok -eq $true -and $r3.exit_code -eq 0); exit_code = $r3.exit_code; rule = $(if ($sc) { $sc.rule } else { $null })
        checks = @($(if ($sc) { $sc.checks | ForEach-Object { [ordered]@{ name = $_.name; ok = $_.ok; roots = $_.roots; root_pids = $_.root_pids; expect_pid = $_.expect_pid } } }))
        config_used = $null; existing_config = $null }
    if ($hadCfg) {
        $table = @(Get-CimInstance Win32_Process)
        $old = ReadJson $cfgFile
        $want = @{ temporal = [int]$livePid; worker = [int]$wPid }
        $oc = @(); $oldOk = [bool]$old
        foreach ($n in @("temporal", "worker")) {
            $c = if ($old) { @($old.components | Where-Object { $_.name -eq $n }) } else { @() }
            if ($c.Count -ne 1 -or -not $c[0].match) { $oc += [ordered]@{ name = $n; ok = $false; note = "không có đúng 1 thành phần '$n' có mẫu match" }; $oldOk = $false; continue }
            $t = Test-CfpRule $table $n ([string]$c[0].match) $want[$n]
            $oc += [ordered]@{ name = $t.name; ok = $t.ok; roots = $t.roots; root_pids = $t.root_pids; expect_pid = $t.expect_pid }
            if (-not $t.ok) { $oldOk = $false }
        }
        $sum.step3.existing_config = [ordered]@{ file = "supervisor.json (có sẵn trước lần chạy)"; ok = $oldOk; checks = $oc }
        Write-Host "  Kiểm lại supervisor.json có sẵn bằng cùng luật: $(if ($oldOk) { 'ĐẠT' } else { 'CHƯA ĐẠT' }) • $(($oc | ForEach-Object { $_.name + ' ' + $(if ($_.ok) { 'đạt' } else { 'chưa đạt' }) + ' (' + (@($_.root_pids) -join ',') + '/' + $_.expect_pid + ')' }) -join ' • ')"
        # v0.4.2.1 (87783): MẶC ĐỊNH dùng mẫu mới vừa kiểm ĐẠT (như -DungCauHinhMoi cũ). Tệp cũ khác bản mới thì đổi tên
        # thành supervisor.cu-<giờ>.json làm bản sao lưu, KHÔNG xóa. -GiuCauHinhCu: giữ tệp cũ nếu kiểm lại ĐẠT.
        if ($GiuCauHinhCu) {
            if ($oldOk) { $sum.step3.config_used = "supervisor.json (có sẵn, đã kiểm lại ĐẠT, giữ theo -GiuCauHinhCu)" }
            else {
                $sum.step3.ok = $false
                $sum.notes += "supervisor.json có sẵn có mẫu nhận diện SAI theo cùng luật và lệnh có -GiuCauHinhCu: không chạy Observe. Chạy lại lệnh không có -GiuCauHinhCu để dùng bản đã kiểm ĐẠT (tệp cũ được đổi tên, không xóa)."
            }
        } elseif ($sum.step3.ok -and (Test-Path -LiteralPath $draftFile)) {
            # v0.4.2.2 (87783 ghi chú m4): đổi tên an toàn. Đọc SHA256 tệp cũ và bản mới trước; bản .cu phải chưa tồn tại;
            # sau khi đổi tên, bản .cu phải có và đúng SHA256 tệp cũ; sau khi chép, supervisor.json phải đúng SHA256 bản mới.
            # Lỗi ở bất kỳ bước nào: đưa tệp cũ về chỗ cũ (nếu đã chuyển), giữ nguyên tệp cũ, bước 3 CHƯA ĐẠT, không chạy Observe.
            $ec = $sum.step3.existing_config
            $oldSha = $null; $newSha = $null
            try { $oldSha = (Get-FileHash -LiteralPath $cfgFile -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant(); $newSha = (Get-FileHash -LiteralPath $draftFile -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant() } catch {}
            $ec.sha256_old = $oldSha; $ec.sha256_new = $newSha
            if ($oldSha -and $newSha -and $oldSha -eq $newSha) { $sum.step3.config_used = "supervisor.json (trùng từng byte với bản vừa kiểm ĐẠT)" }
            else {
                $bak = Join-Path $Sup ("supervisor.cu-" + $stamp + ".json")
                $moved = $false
                try {
                    if (-not ($oldSha -and $newSha)) { throw "không đọc được SHA256 của supervisor.json cũ hoặc bản nháp" }
                    if (Test-Path -LiteralPath $bak) { throw "đã có $(Split-Path -Leaf $bak), không ghi đè" }
                    Move-Item -LiteralPath $cfgFile -Destination $bak -ErrorAction Stop; $moved = $true
                    if (-not (Test-Path -LiteralPath $bak -PathType Leaf)) { throw "không thấy bản .cu sau khi đổi tên" }
                    $bakSha = (Get-FileHash -LiteralPath $bak -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant()
                    if ($bakSha -ne $oldSha) { throw "SHA256 bản .cu ($bakSha) khác SHA256 tệp cũ ($oldSha)" }
                    Copy-Item -LiteralPath $draftFile -Destination $cfgFile -ErrorAction Stop
                    $curSha = (Get-FileHash -LiteralPath $cfgFile -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant()
                    if ($curSha -ne $newSha) { throw "SHA256 supervisor.json sau khi chép ($curSha) khác bản mới ($newSha)" }
                    $ec.backup_file = (Split-Path -Leaf $bak); $ec.backup_sha256 = $bakSha; $ec.replace_ok = $true
                    $sum.step3.config_used = "supervisor.json mới (mẫu mới, đã kiểm ĐẠT); tệp cũ đổi tên thành $(Split-Path -Leaf $bak), không xóa"
                    $sum.notes += "Đã dùng supervisor.json mẫu mới đã kiểm ĐẠT (mặc định từ v0.4.2.1); tệp cũ giữ ở $(Split-Path -Leaf $bak), SHA256 khớp tệp cũ, không xóa."
                } catch {
                    $why = $_.Exception.Message; $restore = $null
                    if ($moved -and -not (Test-Path -LiteralPath $cfgFile) -and (Test-Path -LiteralPath $bak -PathType Leaf)) {
                        try { Move-Item -LiteralPath $bak -Destination $cfgFile -ErrorAction Stop; $restore = "đã đưa tệp cũ về supervisor.json" } catch { $restore = "CHƯA đưa được tệp cũ về; tệp cũ nằm ở $(Split-Path -Leaf $bak)" }
                    }
                    $nowSha = $null; try { $nowSha = (Get-FileHash -LiteralPath $cfgFile -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant() } catch {}
                    $ec.replace_ok = $false; $ec.replace_error = $why; $ec.restore = $restore; $ec.sha256_after = $nowSha; $ec.old_kept = [bool]($nowSha -and $nowSha -eq $oldSha)
                    $sum.step3.ok = $false
                    $sum.notes += "Không thay được supervisor.json bằng bản mới ($why)$(if ($restore) { '; ' + $restore }). Tệp cũ giữ nguyên$(if (-not $ec.old_kept) { ' (CẦN XEM: SHA256 hiện tại khác tệp cũ)' }). Không chạy Observe."
                    Write-Host "  Không thay supervisor.json: $why$(if ($restore) { ' • ' + $restore })"
                }
            }
        } elseif ($sum.step3.ok) {
            $sum.step3.ok = $false
            $sum.notes += "Không thấy supervisor.draft.json sau bước 3: không chạy Observe."
        }
    } elseif ($sum.step3.ok) { $sum.step3.config_used = "supervisor.json (vừa tạo, đã kiểm ĐẠT)" }
} else { $sum.step3 = [ordered]@{ ok = $false; exit_code = $null; rule = $null; checks = @(); skipped = "thiếu PID Temporal hoặc Worker"; config_used = $null; existing_config = $null } }
# Bước 3 chưa đạt thì KHÔNG chạy Observe: Supervisor không được báo GREEN khi luật nhận diện chưa khớp đúng PID (chỉ đạo 18/12).
$cfg = if ($sum.step3.ok) { ReadJson $cfgFile } else { $null }
if (-not $sum.step3.ok) { $sum.notes += "Bước 3 nhận diện CHƯA ĐẠT: không chạy Observe; trạng thái ghi YELLOW kèm lý do (xem buoc-3-tu-kiem.json)." }

# 4. Sao lưu trực tuyến + khôi phục thử + chạy thử Temporal tạm trên bản khôi phục (chỉ khi bước 1 PASS)
if ($sum.precheck_verdict -eq "PASS") {
    $bArgs = @{ DbPath = $DbPath; BackupRoot = $BackupRoot; LiveAddress = $LiveAddress }
    if ($Python) { $bArgs.Python = $Python }
    if ($pre.live_temporal_exe) { $bArgs.TemporalExe = [string]$pre.live_temporal_exe }
    if ($livePid) { $bArgs.LiveTemporalPid = [int]$livePid }   # cùng PID bước 1 đã chứng minh dùng đúng tệp DB
    Step "4-sao-luu-khoi-phuc-thu" { & (Join-Path $Sup "backup-temporal-db.ps1") @bArgs } | Out-Null
} else { $sum.notes += "Bước 1 chưa PASS: KHÔNG sao lưu, vì chưa chứng minh được Temporal đang chạy dùng đúng tệp DB." }
$last = ReadJson (Join-Path $BackupRoot "LAST_RESTORE_TEST.json")
$bev = if ($last) { ReadJson $last.evidence } else { $null }
function UtcOf($v) { if ($v -is [datetime]) { if ($v.Kind -eq "Utc") { return $v }; return $v.ToUniversalTime() }; try { return [datetime]::Parse([string]$v, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::AdjustToUniversal) } catch { return $null } }
$bt = if ($bev) { UtcOf $bev.t_utc } else { $null }
# Evidence chỉ tính là của lần chạy này khi giờ ghi trong đó không sớm hơn lúc lần chạy bắt đầu (yêu cầu của 87783).
$fresh = [bool]($last -and $bt -and $bt -ge $RunStartUtc)
$sum.backup = [ordered]@{ verdict = $(if ($bev) { $bev.verdict } else { $null }); verdict_note = $(if ($bev) { $bev.verdict_note } else { $null }); gate_open = $(if ($bev) { $bev.gate_open } else { $null })
    from_this_run = [bool]$fresh; evidence_sha256 = $(if ($last) { $last.sha256 } else { $null })
    workflows_live = $(if ($bev) { $bev.serve_test.workflows_live } else { $null }); workflows_restored = $(if ($bev) { $bev.serve_test.workflows_restored } else { $null })
    workflows_live_by_ns = $(if ($bev) { $bev.serve_test.workflows_live_by_ns } else { $null }); workflows_restored_by_ns = $(if ($bev) { $bev.serve_test.workflows_restored_by_ns } else { $null })
    count_errors = [object[]]@($(if ($bev) { $bev.serve_test.count_errors }) | Where-Object { $_ })
    zero_confirmed = [object[]]@($(if ($bev) { $bev.serve_test.zero_confirmed }) | Where-Object { $_ })
    temporal_cli_version = $(if ($bev -and $bev.cli) { $bev.cli.version } else { $null })
    live_temporal_pid_backup = $(if ($bev) { $bev.live_temporal_pid } else { $null }); live_temporal_pid_source = $(if ($bev) { $bev.live_temporal_pid_source } else { $null })
    pid_match_precheck = $(if ($bev -and $livePid) { [bool]([int]"$($bev.live_temporal_pid)" -eq [int]$livePid) } else { $null }) }

# 5. Supervisor một nhịp, chế độ Observe (không khởi động, không dừng gì)
# v0.4.2.1 (87783 điểm d): Supervisor chạy trong TIẾN TRÌNH RIÊNG (cùng powershell đang chạy lệnh này), để biết chắc
#   tiến trình ghi heartbeat đã kết thúc. Observe chỉ tính là ĐÃ CHẠY trong lần này khi đủ cả 5 điều kiện ở observe_check.
$observeRan = $false
$sum.observe_check = [ordered]@{ ran = $false; step5_exit_code = $null; hb_t_utc = $null; hb_after_run_start = $false; hb_version = $null; hb_version_ok = $false
    hb_supervisor_pid = $null; hb_pid_is_child = $false; hb_pid_exited = $false; hb_status_supervisor = $null; reasons = @() }
if ($cfg) {
    $sdir0 = [string]$cfg.state_dir
    $hbFile = if ($sdir0) { Join-Path $sdir0 "supervisor-heartbeat.json" } else { $null }
    $psExe = $null; try { $psExe = (Get-Process -Id $PID).Path } catch {}
    if (-not $psExe) { $psExe = Join-Path $PSHOME "powershell.exe" }
    $supPs1 = Join-Path $Sup "supervisor.ps1"
    $r5 = Step "5-supervisor-observe-1-nhip" { & $psExe -NoProfile -ExecutionPolicy Bypass -File $supPs1 -Config $cfgFile -Mode Observe -Once }
    $oc = $sum.observe_check
    $oc.step5_exit_code = $r5.exit_code
    $hb = if ($hbFile) { ReadJson $hbFile } else { $null }
    if ($r5.exit_code -ne 0) { $oc.reasons += "bước 5 thoát mã $(if ($null -eq $r5.exit_code) { 'không có' } else { $r5.exit_code })$(if ($r5.exit_code -eq 3) { ' (Supervisor khác đang giữ khóa)' } elseif ($r5.exit_code -eq 4) { ' (nhịp Observe lỗi)' })" }
    if (-not $hb) { $oc.reasons += "không đọc được supervisor-heartbeat.json" }
    else {
        $ht = UtcOf $hb.t_utc
        $oc.hb_t_utc = $(if ($ht) { $ht.ToString("yyyy-MM-ddTHH:mm:ssZ") } else { [string]$hb.t_utc })
        $oc.hb_after_run_start = [bool]($ht -and $ht -ge $RunStartUtc)
        if (-not $oc.hb_after_run_start) { $oc.reasons += "heartbeat không được ghi trong lần chạy này" }
        $oc.hb_version = [string]$hb.version
        $oc.hb_version_ok = [bool]($oc.hb_version -cmatch '^0\.4\.2(\.[0-9]+)*\z')
        if (-not $oc.hb_version_ok) { $oc.reasons += "phiên bản Supervisor trong heartbeat không phải 0.4.2(.x)" }
        $oc.hb_supervisor_pid = $hb.supervisor_pid
        $hp = 0; $pidOk = [int]::TryParse([string]$hb.supervisor_pid, [ref]$hp) -and $hp -gt 0
        $oc.hb_pid_is_child = [bool]($pidOk -and $hp -ne $PID)
        $oc.hb_pid_exited = [bool]($pidOk -and -not (Alive $hp))
        if (-not ($oc.hb_pid_is_child -and $oc.hb_pid_exited)) { $oc.reasons += "tiến trình ghi heartbeat không phải tiến trình Observe vừa chạy và đã kết thúc" }
        $oc.hb_status_supervisor = [string]$hb.status
    }
    $observeRan = ($oc.reasons.Count -eq 0)
    $oc.ran = $observeRan
}
# 6. Trạng thái cho Diễn đàn 3374 / Link Mẫu 505 (ghi tệp, không gửi). Chỉ khi Observe đã chạy trong lần này.
# v0.4.2.2 (87783 ghi chú m5): lấy mã thoát bước 6 và kiểm generated_utc7 của status-lenovo.json không cũ hơn lúc bắt đầu
#   lần chạy (so theo phút, vì generated_utc7 ghi đến phút). Không đạt: YELLOW, không chép status cũ, không áp trần lên tệp cũ.
$statusFresh = $false
$sum.status_check = [ordered]@{ fresh = $false; step6_exit_code = $null; step6_error = $null; generated_utc7 = $null; run_start_utc7_minute = $RunStartUtc.AddHours(7).ToString("yyyy-MM-dd HH:mm"); reasons = @() }
if ($observeRan) {
    $r6 = Step "6-xuat-trang-thai" { & (Join-Path $Sup "export-status.ps1") -Config $cfgFile -BackupRoot $BackupRoot }
    $sc6 = $sum.status_check
    $sc6.step6_exit_code = $r6.exit_code; $sc6.step6_error = $r6.error
    if ($r6.exit_code -ne 0 -or $r6.error) { $sc6.reasons += "bước 6 thoát mã $(if ($null -eq $r6.exit_code) { 'không có' } else { $r6.exit_code })$(if ($r6.error) { ' (lỗi)' })" }
    $st6 = ReadJson (Join-Path ([string]$cfg.state_dir) "status-lenovo.json")
    if (-not $st6) { $sc6.reasons += "không đọc được status-lenovo.json" }
    else {
        $sc6.generated_utc7 = [string]$st6.generated_utc7
        $g7 = [datetime]::MinValue
        $okG = [datetime]::TryParseExact($sc6.generated_utc7, "yyyy-MM-dd HH:mm", [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$g7)
        $startMin7 = [datetime]::ParseExact($sc6.run_start_utc7_minute, "yyyy-MM-dd HH:mm", [Globalization.CultureInfo]::InvariantCulture)
        if (-not ($okG -and $g7 -ge $startMin7)) { $sc6.reasons += "status-lenovo.json không được ghi trong lần chạy này (generated_utc7 $($sc6.generated_utc7))" }
    }
    $statusFresh = ($sc6.reasons.Count -eq 0)
    $sc6.fresh = $statusFresh
}

# 6b. Trạng thái Observe theo observe_status của 87788 r8.1 (một công thức): GREEN chỉ khi bước 3 nhận diện ĐẠT và cấu hình
#     được kiểm trong chính lần chạy này, đọc được số Workflow, sao lưu/phục hồi PASS. Thiếu -> tối đa YELLOW; sao lưu FAIL -> RED.
$red = @(); $yel = @()
if (-not $sum.step3.ok) { $yel += "nhận diện hoặc cấu hình Observe chưa được kiểm ĐẠT trong lần chạy này (bước 3)" }
if (-not $sum.backup.verdict) { $yel += "sao lưu/phục hồi chưa có trong lần chạy này" }
elseif ($sum.backup.verdict -ceq "FAIL") { $red += "sao lưu/phục hồi FAIL" }
elseif ($sum.backup.verdict -cne "PASS") { $yel += "sao lưu/phục hồi $($sum.backup.verdict)" }
# counts hợp lệ theo LUAT_CHUNG_SO_WORKFLOW_87783 bản 3, mục 2 và 2a: tên hợp lệ; chỉ bỏ đúng temporal-system (khác hoa thường = không hợp lệ); by_ns không rỗng sau khi bỏ, mỗi giá trị nguyên ≥ 0, total = tổng by_ns.
function Counts-Valid($total, $byNs) {
    if ($null -eq $total -or $null -eq $byNs) { return $false }
    $all = @($byNs.PSObject.Properties)
    if (@($all | Where-Object { ($_.Name -cnotmatch '^[A-Za-z0-9][A-Za-z0-9._-]*\z') -or (($_.Name -ieq "temporal-system") -and ($_.Name -cne "temporal-system")) }).Count) { return $false }   # luật chung bản 3, mục 2a
    $props = @($all | Where-Object { $_.Name -cne "temporal-system" })   # -cne: chỉ bỏ đúng chữ thường
    if ($props.Count -eq 0) { return $false }
    $t = [long]0
    foreach ($p in $props) { $v = $p.Value; if ($v -is [bool] -or "$v" -cnotmatch '^[0-9]+\z') { return $false }; $t += [long]$v }
    return [bool]($t -eq [long]$total)
}
$sum.backup.counts_valid_live = Counts-Valid $sum.backup.workflows_live $sum.backup.workflows_live_by_ns
$sum.backup.counts_valid_restored = Counts-Valid $sum.backup.workflows_restored $sum.backup.workflows_restored_by_ns
if (-not ($sum.backup.counts_valid_live -and $sum.backup.counts_valid_restored)) { $yel += "không đọc được số Workflow hợp lệ theo từng namespace" }
if (-not $sum.backup.from_this_run) { $yel += "Evidence sao lưu không thuộc lần chạy này" }
if ($cfg -and -not $observeRan) { $yel += "Observe không chạy trọn trong lần này: " + ($sum.observe_check.reasons -join "; ") }
if ($observeRan -and -not $statusFresh) { $yel += "trạng thái bước 6 không thuộc lần chạy này: " + ($sum.status_check.reasons -join "; ") }
$capMax = if ($red.Count) { "RED" } elseif ($yel.Count) { "YELLOW" } else { "GREEN" }
$sum.observe_status = [ordered]@{ rule = "87788 r8.4 observe_status + LUAT_CHUNG_SO_WORKFLOW_87783 ban 3"; max = $capMax; reasons = @($red + $yel)
    ghi_ro_0_workflow = [bool]($sum.backup.workflows_live -eq 0 -and $null -ne $sum.backup.workflows_live) }
$rank = @{ GREEN = 0; YELLOW = 1; RED = 2 }
function Cap-Status($file, [string]$field) {
    $j = ReadJson $file; if (-not $j) { return }
    $orig = [string]$j.$field
    # v0.4.2.1: trạng thái gốc trống hoặc không phải đúng GREEN/YELLOW/RED (so phân biệt hoa thường) -> RED.
    $known = [bool]($orig -ceq "GREEN" -or $orig -ceq "YELLOW" -or $orig -ceq "RED")
    $final = if (-not $known) { "RED" } elseif ($rank[$orig] -ge $rank[$capMax]) { $orig } else { $capMax }
    $j | Add-Member -Force -NotePropertyName "${field}_supervisor" -NotePropertyValue $orig
    $j | Add-Member -Force -NotePropertyName $field -NotePropertyValue $final
    $j | Add-Member -Force -NotePropertyName "status_cap" -NotePropertyValue $sum.observe_status
    $j | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $file -Encoding UTF8
}
if ($observeRan -and $statusFresh) {
    $sdir = [string]$cfg.state_dir
    Cap-Status (Join-Path $sdir "status-lenovo.json") "unit_status"
    $md = Join-Path $sdir "status-lenovo.md"
    if (Test-Path -LiteralPath $md) { Add-Content -LiteralPath $md -Encoding UTF8 -Value ("`n**Trạng thái sau đối chiếu (87788 r8.1): tối đa $capMax**" + $(if ($sum.observe_status.reasons.Count) { " • " + ($sum.observe_status.reasons -join " • ") } else { "" }) + $(if ($sum.observe_status.ghi_ro_0_workflow) { " • 0 Workflow (chưa chứng minh lịch sử Workflow)" } else { "" })) }
}

# 7. Temporal và Worker vẫn là đúng tiến trình lúc đầu
$sum.pids_after = [ordered]@{ temporal_alive = $(if ($livePid) { Alive $livePid } else { $null }); worker_alive = $(if ($wPid) { Alive $wPid } else { $null }) }
$sum.live_untouched = (($null -eq $livePid) -or $sum.pids_after.temporal_alive) -and (($null -eq $wPid) -or $sum.pids_after.worker_alive)
Hdr "7-kiem-tien-trinh"; Write-Host "  Temporal PID $livePid còn chạy: $($sum.pids_after.temporal_alive) • Worker PID $wPid còn chạy: $($sum.pids_after.worker_alive)"

# 8. Gom Evidence: phần công khai (87783 đọc) và phần riêng (chỉ trên máy)
Hdr "8-gom-evidence"
function CopyTo($src, $dir, $name) { if ($src -and (Test-Path -LiteralPath $src)) { Copy-Item -LiteralPath $src -Destination (Join-Path $dir $name) -Force; return $true }; return $false }
if ($last) {
    CopyTo (Join-Path $BackupRoot "LAST_RESTORE_TEST.json") $Pub "LAST_RESTORE_TEST.json" | Out-Null
    CopyTo $last.evidence $Pub (Split-Path -Leaf $last.evidence) | Out-Null
    if ($bev -and $bev.serve_test.err_log -and (Test-Path -LiteralPath $bev.serve_test.err_log)) {
        Get-Content -LiteralPath $bev.serve_test.err_log -Tail 200 | Set-Content -LiteralPath (Join-Path $Pub "serve.err.tail200.txt") -Encoding UTF8 }
    # Chẩn đoán Temporal CLI cho 87783 (v0.4.2): phiên bản, từng lệnh đã chạy, mã thoát, stdout/stderr đầu ra (đã che trong script sao lưu).
    if ($bev) {
        [ordered]@{ schema = "cfp-lenovo-cli-diag/1"; runner_version = $RunnerVersion; package_commit = $Commit; ps_version = $sum.ps_version; ps_edition = $sum.ps_edition
            live_address = $sum.live_address; live_address_source = $sum.live_address_source
            precheck_temporal_pid = $livePid; backup_temporal_pid = $bev.live_temporal_pid; backup_pid_source = $bev.live_temporal_pid_source; pid_match_precheck = $sum.backup.pid_match_precheck
            live_port_from_cmd = $bev.live_port_from_cmd; temporal_candidates = $bev.live_temporal_candidates
            temporal_cli = $bev.cli; count_errors = $sum.backup.count_errors; zero_confirmed = $sum.backup.zero_confirmed
            count_detail_live = $bev.serve_test.count_detail_live; count_detail_restored = $bev.serve_test.count_detail_restored
            native_stderr = $bev.serve_test.native_stderr } | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $Pub "chan-doan-temporal-cli.json") -Encoding UTF8
    }
}
if (-not ($observeRan -and $statusFresh)) {
    # Không chép heartbeat/status cũ: Observe không chạy trọn trong lần này (bước 3 chưa đạt, hoặc bước 5 không qua
    # observe_check). Trạng thái tối đa YELLOW, kèm lý do (87783, điều kiện 3 và điểm d).
    [ordered]@{ schema = "cfp-lenovo-status/1"; generated_utc7 = (Get-Date).ToUniversalTime().AddHours(7).ToString("yyyy-MM-dd HH:mm"); mode = "Observe"
        unit_status = $capMax; reason = $(if (-not $cfg) { "nhận diện CHƯA ĐẠT ở bước 3: không chạy Observe trong lần chạy này" } elseif (-not $observeRan) { "Observe không chạy trọn trong lần này: " + ($sum.observe_check.reasons -join "; ") } else { "trạng thái bước 6 không thuộc lần chạy này: " + ($sum.status_check.reasons -join "; ") }); observe_ran = [bool]$observeRan; status_fresh = [bool]$statusFresh
        observe_check = $sum.observe_check; status_check = $sum.status_check; status_cap = $sum.observe_status; step3 = $sum.step3 } | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $Pub "status-lenovo.json") -Encoding UTF8
}
if ($cfg) { CopyTo $cfgFile $Prv "supervisor.json" | Out-Null }   # có dòng lệnh Worker: giữ riêng
if ($observeRan) {
    $sd = [string]$cfg.state_dir
    CopyTo (Join-Path $sd "supervisor-heartbeat.json") $Pub "supervisor-heartbeat.json" | Out-Null
    Cap-Status (Join-Path $Pub "supervisor-heartbeat.json") "status"   # bản công khai mang mức trần r8.1; tệp gốc của Supervisor giữ nguyên
    if ($statusFresh) {
        CopyTo (Join-Path $sd "status-lenovo.json") $Pub "status-lenovo.json" | Out-Null
        CopyTo (Join-Path $sd "status-lenovo.md") $Pub "status-lenovo.md" | Out-Null
    }
}
# Trạng thái công khai sau áp trần (dùng cho mã thoát): heartbeat và status-lenovo của lần chạy này.
$pubHb = ReadJson (Join-Path $Pub "supervisor-heartbeat.json"); $pubSt = ReadJson (Join-Path $Pub "status-lenovo.json")
$sum.public_status = [ordered]@{ observe_ran = [bool]$observeRan; status_fresh = [bool]$statusFresh
    heartbeat_status = $(if ($observeRan -and $pubHb) { [string]$pubHb.status } else { $null })
    heartbeat_status_supervisor = $(if ($observeRan -and $pubHb) { [string]$pubHb.status_supervisor } else { $null })
    unit_status = $(if ($pubSt) { [string]$pubSt.unit_status } else { $null }) }
# Quét trước khi công khai (cùng quy tắc public_evidence_problems của 87788): email, chuỗi dài giống token, trường đăng nhập.
# v0.4.2: email và chuỗi dài giống token được CHE ngay trong bản công khai (bản gốc giữ ở rieng, ghi cả hai SHA256);
# chỉ tệp có trường đăng nhập mới bị chuyển cả tệp sang rieng. Lần chạy 18/12 14:07 mất Evidence sao lưu vì cả tệp bị chuyển.
$sum.t_utc_end = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
$sum | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $Pub "tong-ket.json") -Encoding UTF8
$moved = @(); $masked = @()
$reMail = '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'; $reTok = '\b[A-Za-z0-9_\-]{40,}\b'
function Scan-Public($txt) {
    $w = @()
    if ($txt -match $reMail) { $w += "email" }
    foreach ($m in [regex]::Matches($txt, $reTok)) { if ($m.Value -cnotmatch '^([0-9a-f]{40}|[0-9a-f]{64})$') { $w += "chuỗi dài giống token"; break } }
    if ($txt -match '"(password|access_token|refresh_token|set-cookie|authorization)"\s*:') { $w += "trường đăng nhập" }
    return ,$w
}
# Trả về: $null (sạch), hoặc bản ghi { kind = "masked" | "moved", ... }.
function Clean-Public($f) {
    $txt = Get-Content -Raw -Encoding UTF8 -LiteralPath $f.FullName
    $why = Scan-Public $txt
    if (-not $why.Count) { return $null }
    if ($why -contains "trường đăng nhập") { Move-Item -LiteralPath $f.FullName -Destination (Join-Path $Prv $f.Name) -Force; return [ordered]@{ kind = "moved"; file = $f.Name; why = ($why -join ", ") } }
    $shaOrig = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    Copy-Item -LiteralPath $f.FullName -Destination (Join-Path $Prv $f.Name) -Force   # bản gốc chỉ giữ trên máy
    $cnt = @{ n = 0 }
    # Ngữ cảnh (24 ký tự đứng TRƯỚC mỗi chỗ che, tối đa 3) để 87783 biết trường nào bị che mà không lộ chuỗi.
    $ctx = @(foreach ($m in @([regex]::Matches($txt, $reTok) | Where-Object { $_.Value -cnotmatch '^([0-9a-f]{40}|[0-9a-f]{64})$' } | Select-Object -First 3)) {
        $a = [Math]::Max(0, $m.Index - 24); ($txt.Substring($a, $m.Index - $a) -replace $reMail, "[email]" -replace '\s+', ' ') + "<che " + $m.Length + " ký tự>" })
    $txt2 = [regex]::Replace($txt, $reMail, [Text.RegularExpressions.MatchEvaluator] { param($m) $cnt.n++; "[email]" })
    $txt2 = [regex]::Replace($txt2, $reTok, [Text.RegularExpressions.MatchEvaluator] { param($m) if ($m.Value -cmatch '^([0-9a-f]{40}|[0-9a-f]{64})$') { $m.Value } else { $cnt.n++; "[chuoi-dai-da-che]" } })
    Set-Content -LiteralPath $f.FullName -Value $txt2 -Encoding UTF8 -NoNewline
    $left = Scan-Public $txt2
    if ($left.Count) { Move-Item -LiteralPath $f.FullName -Destination (Join-Path $Prv ($f.Name + ".da-che")) -Force; return [ordered]@{ kind = "moved"; file = $f.Name; why = "che chưa sạch: " + ($left -join ", ") } }
    return [ordered]@{ kind = "masked"; file = $f.Name; why = ($why -join ", "); replaced = $cnt.n; context = $ctx; sha256_original_in_rieng = $shaOrig }
}
foreach ($f in @(Get-ChildItem -LiteralPath $Pub -File)) {
    $r = Clean-Public $f
    if ($r -and $r.kind -eq "moved") { $moved += $r } elseif ($r) { $masked += $r }
}
if ($masked.Count) { $sum.masked_in_public = $masked }
if ($moved.Count) { $sum.moved_to_private = $moved }
if ($masked.Count -or $moved.Count) {
    $tk = Join-Path $Pub "tong-ket.json"
    $sum | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $tk -Encoding UTF8
    $r = Clean-Public (Get-Item -LiteralPath $tk)   # tổng kết viết lại từ dữ liệu gốc: che lần nữa
    if ($r -and $r.kind -eq "moved") { Write-Host "  tong-ket.json không che sạch được, đã chuyển sang rieng" }
}
$lines = foreach ($f in @(Get-ChildItem -LiteralPath $Pub -File | Where-Object { $_.Name -ne "SHA256SUMS" } | Sort-Object Name)) { (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant() + "  " + $f.Name }
[IO.File]::WriteAllText((Join-Path $Pub "SHA256SUMS"), (($lines -join "`n") + "`n"), (New-Object Text.UTF8Encoding($false)))
# Một tệp văn bản gộp mọi tệp công khai, để đính kèm khi ứng dụng không nhận .zip. Mỗi phần có SHA256 để đối chiếu với SHA256SUMS.
$gop = Join-Path $OutDir "evidence-lenovo-$stamp.txt"
# v0.4.2 (ghi chú 87783): nội dung mỗi phần giữ NGUYÊN từng byte (không cắt dòng cuối). Dòng BẮT ĐẦU ghi bom=0|1 và bytes=N
# (số byte sau BOM); dựng lại tệp = (EF BB BF nếu bom=1) + N byte UTF-8 ngay sau dòng BẮT ĐẦU, rồi so với sha256.
# Tệp không phải UTF-8 hợp lệ thì ghi ma=base64 (nội dung là base64 của cả tệp).
$utf8 = New-Object Text.UTF8Encoding($false, $true)
$sb = New-Object Text.StringBuilder
[void]$sb.Append("CFP+ • Evidence Lenovo • $stamp (UTC+7) • gói $Commit`n")
[void]$sb.Append("Mỗi phần: dòng ===== BẮT ĐẦU tên • sha256 … • bom=0|1 • bytes=N • ma=utf8|base64 =====, rồi đúng N byte nội dung, rồi xuống dòng và ===== KẾT THÚC tên =====.`n`n")
foreach ($f in @(Get-ChildItem -LiteralPath $Pub -File | Sort-Object { if ($_.Name -eq "SHA256SUMS") { 0 } else { 1 } }, Name)) {
    $raw = [IO.File]::ReadAllBytes($f.FullName)
    $bom = ($raw.Length -ge 3 -and $raw[0] -eq 0xEF -and $raw[1] -eq 0xBB -and $raw[2] -eq 0xBF)
    $off = if ($bom) { 3 } else { 0 }
    $body = New-Object byte[] ($raw.Length - $off); [Array]::Copy($raw, $off, $body, 0, $raw.Length - $off)
    $txt = $null; try { $txt = $utf8.GetString($body) } catch { $txt = $null }
    $hx = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($null -ne $txt) {
        [void]$sb.Append("===== BẮT ĐẦU $($f.Name) • sha256 $hx • bom=$([int]$bom) • bytes=$($body.Length) • ma=utf8 =====`n"); [void]$sb.Append($txt)
    } else {
        $b64 = [Convert]::ToBase64String($raw)
        [void]$sb.Append("===== BẮT ĐẦU $($f.Name) • sha256 $hx • bom=0 • bytes=$($b64.Length) • ma=base64 =====`n"); [void]$sb.Append($b64)
    }
    [void]$sb.Append("`n===== KẾT THÚC $($f.Name) =====`n`n")
}
[IO.File]::WriteAllText($gop, $sb.ToString(), (New-Object Text.UTF8Encoding($false)))
$zip = Join-Path $OutDir "evidence-lenovo-$stamp.zip"
try { Compress-Archive -Path (Join-Path $Pub "*") -DestinationPath $zip -Force } catch { Write-Host "  Không nén được: $($_.Exception.Message)" }

Hdr "KẾT QUẢ"
Write-Host "  Đối chiếu DB      : $($sum.precheck_verdict)"
Write-Host "  Sao lưu + khôi phục: $($sum.backup.verdict) • cổng thử khởi động lại: $(if ($sum.backup.gate_open -eq $true) { 'MỞ khi 87783 xác nhận' } else { 'ĐÓNG' }) • Workflow khôi phục/đang chạy: $($sum.backup.workflows_restored)/$($sum.backup.workflows_live)"
Write-Host "  Bước 3 nhận diện   : $(if ($sum.step3.ok) { 'ĐẠT' } else { 'CHƯA ĐẠT (không chạy Observe)' }) • $((@($sum.step3.checks) | ForEach-Object { $_.name + ' ' + $(if ($_.ok) { 'đạt' } else { 'chưa đạt' }) + ' (' + (@($_.root_pids) -join ',') + '/' + $_.expect_pid + ')' }) -join ' • ')"
if ($sum.step3.existing_config) { Write-Host "  supervisor.json sẵn : $(if ($sum.step3.existing_config.ok) { 'kiểm lại ĐẠT' } else { 'mẫu SAI theo cùng luật' }) • dùng cho Observe: $(if ($sum.step3.config_used) { $sum.step3.config_used } else { 'không (không chạy Observe)' })" }
Write-Host "  Observe lần này    : $(if ($observeRan) { 'ĐÃ CHẠY (bước 5 mã 0, heartbeat mới, phiên bản ' + $sum.observe_check.hb_version + ', tiến trình đã kết thúc)' } elseif (-not $cfg) { 'KHÔNG chạy (bước 3)' } else { 'KHÔNG tính: ' + ($sum.observe_check.reasons -join '; ') })"
Write-Host "  Trạng thái bước 6  : $(if ($statusFresh) { 'mới (mã 0, ' + $sum.status_check.generated_utc7 + ' UTC+7)' } elseif (-not $observeRan) { 'không chạy' } else { 'KHÔNG tính: ' + ($sum.status_check.reasons -join '; ') })"
Write-Host "  Trạng thái công khai: heartbeat $(if ($sum.public_status.heartbeat_status) { $sum.public_status.heartbeat_status + ' (Supervisor báo ' + $sum.public_status.heartbeat_status_supervisor + ')' } else { 'không chép (Observe không chạy trọn)' }) • status-lenovo $($sum.public_status.unit_status)"
Write-Host "  Trạng thái Observe  : tối đa $($sum.observe_status.max)$(if ($sum.observe_status.reasons.Count) { ' • ' + ($sum.observe_status.reasons -join ' • ') })$(if ($sum.observe_status.ghi_ro_0_workflow) { ' • 0 Workflow (chưa chứng minh lịch sử Workflow)' })"
Write-Host "  Temporal CLI       : $($sum.backup.temporal_cli_version) • đọc Workflow tại $($sum.live_address) ($($sum.live_address_source))"
Write-Host "  PID Temporal       : bước 1 = $livePid • sao lưu dùng = $($sum.backup.live_temporal_pid_backup) • khớp: $($sum.backup.pid_match_precheck)"
if (@($sum.backup.count_errors).Count) { Write-Host "  count_errors       : $(@($sum.backup.count_errors) -join ' | ')  (KHÔNG tự nới cổng; gửi 87783)" }
Write-Host "  Temporal/Worker    : $(if ($sum.live_untouched) { 'vẫn chạy, không bị đụng' } else { 'CẦN XEM NGAY' })"
if ($masked.Count) { Write-Host "  Đã che trong bản công khai: $(($masked | ForEach-Object { $_.file + ' (' + $_.why + ', ' + $_.replaced + ' chỗ)' }) -join '; ') • bản gốc ở rieng" }
if ($moved.Count) { Write-Host "  Chuyển sang riêng  : $(($moved | ForEach-Object { $_.file + ' (' + $_.why + ')' }) -join '; ')" }
Write-Host "  Evidence công khai : $Pub"
Write-Host "  Tệp văn bản gộp    : $gop"
Write-Host ("  SHA256 tệp gộp     : " + (Get-FileHash -LiteralPath $gop -Algorithm SHA256).Hash.ToLowerInvariant())
if (Test-Path -LiteralPath $zip) { Write-Host "  Tệp nén            : $zip"; Write-Host ("  SHA256 tệp nén     : " + (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()) }
Write-Host "  KHÔNG khởi động lại Windows. Chờ 87783 xác nhận Evidence."
try { Stop-Transcript | Out-Null } catch {}
# Mã thoát: 0 khi đối chiếu DB PASS, bước 3 nhận diện ĐẠT, sao lưu + khôi phục PASS của lần này, Temporal/Worker không bị đụng,
# trần observe_status GREEN, Observe ĐÃ CHẠY trọn trong lần này, bước 6 thoát 0 và status-lenovo ghi trong lần này (v0.4.2.2), và trạng thái công khai sau áp trần (heartbeat + status-lenovo)
# đúng GREEN (v0.4.2.1, 87783 điểm d). 1 cho mọi trường hợp khác.
exit $(if ($sum.precheck_verdict -eq "PASS" -and $sum.step3.ok -and $sum.backup.verdict -ceq "PASS" -and $sum.backup.from_this_run -and $sum.live_untouched -and $sum.observe_status.max -ceq "GREEN" -and $observeRan -and $statusFresh -and $sum.public_status.heartbeat_status -ceq "GREEN" -and $sum.public_status.unit_status -ceq "GREEN") { 0 } else { 1 })
