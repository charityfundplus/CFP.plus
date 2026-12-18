# CFP+ • Chạy một lệnh trên Lenovo: đối chiếu DB → chẩn đoán → cấu hình → sao lưu + khôi phục thử → Observe → trạng thái
# 6776 • v0.4 • SANDBOX. Dành cho người hoặc Codex/Claude Code ngồi ở máy Lenovo.
# KHÔNG: dừng Worker hay Temporal, khởi động lại Windows, đăng ký Task Scheduler, chuyển Enforce, đẩy gì lên mạng.
# Sao lưu luôn có bước chạy thử Temporal tạm trên bản khôi phục (không có tùy chọn bỏ qua).
# Kết quả: <Root>\giao-lenovo-evidence\<giờ UTC+7>\cong-khai (để 87783 đọc) và \rieng (chỉ giữ trên máy).
param(
    [string]$Root = "C:\Users\ai69\AppData\Local\CFP-HUB69",
    [string]$DbPath = "",
    [string]$Python = "",
    [int]$TemporalPid = 13168,
    [int]$WorkerPid = 43948,
    [string]$LiveAddress = "127.0.0.1:7233",
    [string]$Commit = ""
)
$ErrorActionPreference = "Continue"
$RunnerVersion = "0.4.1"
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
function Roots($pattern) {
    $tb = @(Get-CimInstance Win32_Process)
    $all = @($tb | Where-Object { $_.CommandLine -and $_.CommandLine -match $pattern }); $ids = @{}; foreach ($p in $all) { $ids[[int]$p.ProcessId] = $true }
    return @($all | Where-Object { -not $ids.ContainsKey([int]$_.ParentProcessId) })
}
function Alive($id) { return [bool](@(Get-CimInstance Win32_Process -Filter "ProcessId=$([int]$id)").Count) }
function ReadJson($p) { if ($p -and (Test-Path -LiteralPath $p)) { try { return Get-Content -Raw -Encoding UTF8 -LiteralPath $p | ConvertFrom-Json } catch { return $null } }; return $null }

# 1. Đối chiếu Temporal đang chạy dùng đúng tệp DB (lưu ý 3 của 87783)
$preFile = Join-Path $Pub "precheck.json"
Step "1-doi-chieu-db" { & (Join-Path $PSScriptRoot "kiem-db-dang-chay.ps1") -DbPath $DbPath -ExpectTemporalPid $TemporalPid -ExpectWorkerPid $WorkerPid -Out $preFile } | Out-Null
$pre = ReadJson $preFile
$sum.precheck_verdict = if ($pre) { $pre.verdict } else { "KHÔNG CÓ" }
$livePid = if ($pre -and $pre.live_temporal_pid) { [int]$pre.live_temporal_pid } else { $null }
# Worker: PID anh xác nhận nếu còn chạy; không thì tìm 1 tiến trình python gốc có 'worker' trong dòng lệnh
$wPid = if (Alive $WorkerPid) { $WorkerPid } else { $c = @(Roots 'python(\.exe)?"?\s+.*worker'); if ($c.Count -eq 1) { [int]$c[0].ProcessId } else { $null } }
$sum.pids_before = [ordered]@{ temporal = $livePid; worker = $wPid }
if (-not $wPid) { $sum.notes += "Không xác định được đúng 1 Worker: bỏ bước tạo cấu hình và Observe." }

# 2. Chẩn đoán (chỉ đọc; xuất XML tác vụ vào phần riêng)
Step "2-chan-doan" { & (Join-Path $Sup "diagnose.ps1") -Out (Join-Path $Prv "diagnose") } | Out-Null

# 3. Cấu hình supervisor.json từ PID đang chạy (không ghi đè tệp có sẵn)
$cfgFile = Join-Path $Sup "supervisor.json"
if ($livePid -and $wPid) {
    Step "3-tao-cau-hinh" { & (Join-Path $Sup "discover-config.ps1") -TemporalPid $livePid -WorkerPid $wPid -StateDir (Join-Path $Root "supervisor\state") -BackupDir $BackupRoot -Out $cfgFile } | Out-Null
}
$cfg = ReadJson $cfgFile

# 4. Sao lưu trực tuyến + khôi phục thử + chạy thử Temporal tạm trên bản khôi phục (chỉ khi bước 1 PASS)
if ($sum.precheck_verdict -eq "PASS") {
    $bArgs = @{ DbPath = $DbPath; BackupRoot = $BackupRoot; LiveAddress = $LiveAddress }
    if ($Python) { $bArgs.Python = $Python }
    if ($pre.live_temporal_exe) { $bArgs.TemporalExe = [string]$pre.live_temporal_exe }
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
    count_errors = [object[]]@($(if ($bev) { $bev.serve_test.count_errors }) | Where-Object { $_ }) }

# 5. Supervisor một nhịp, chế độ Observe (không khởi động, không dừng gì)
if ($cfg) { Step "5-supervisor-observe-1-nhip" { & (Join-Path $Sup "supervisor.ps1") -Config $cfgFile -Mode Observe -Once } | Out-Null }
# 6. Trạng thái cho Diễn đàn 3374 / Link Mẫu 505 (ghi tệp, không gửi)
if ($cfg) { Step "6-xuat-trang-thai" { & (Join-Path $Sup "export-status.ps1") -Config $cfgFile -BackupRoot $BackupRoot } | Out-Null }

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
}
if ($cfg) {
    $sd = [string]$cfg.state_dir
    CopyTo (Join-Path $sd "supervisor-heartbeat.json") $Pub "supervisor-heartbeat.json" | Out-Null
    CopyTo (Join-Path $sd "status-lenovo.json") $Pub "status-lenovo.json" | Out-Null
    CopyTo (Join-Path $sd "status-lenovo.md") $Pub "status-lenovo.md" | Out-Null
    CopyTo $cfgFile $Prv "supervisor.json" | Out-Null   # có dòng lệnh Worker: giữ riêng
}
# Quét trước khi công khai (cùng quy tắc public_evidence_problems của 87788): email, chuỗi dài giống token, trường đăng nhập.
$sum.t_utc_end = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
$sum | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $Pub "tong-ket.json") -Encoding UTF8
$moved = @()
foreach ($f in @(Get-ChildItem -LiteralPath $Pub -File)) {
    $txt = Get-Content -Raw -Encoding UTF8 -LiteralPath $f.FullName
    $why = @()
    if ($txt -match '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}') { $why += "email" }
    foreach ($m in [regex]::Matches($txt, '\b[A-Za-z0-9_\-]{40,}\b')) { if ($m.Value -cnotmatch '^([0-9a-f]{40}|[0-9a-f]{64})$') { $why += "chuỗi dài giống token"; break } }
    if ($txt -match '"(password|access_token|refresh_token|set-cookie|authorization)"\s*:') { $why += "trường đăng nhập" }
    if ($why.Count) { Move-Item -LiteralPath $f.FullName -Destination (Join-Path $Prv $f.Name) -Force; $moved += [ordered]@{ file = $f.Name; why = ($why -join ", ") } }
}
if ($moved.Count) { $sum.moved_to_private = $moved; $sum | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $Pub "tong-ket.json") -Encoding UTF8 }
$lines = foreach ($f in @(Get-ChildItem -LiteralPath $Pub -File | Where-Object { $_.Name -ne "SHA256SUMS" } | Sort-Object Name)) { (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant() + "  " + $f.Name }
[IO.File]::WriteAllText((Join-Path $Pub "SHA256SUMS"), (($lines -join "`n") + "`n"), (New-Object Text.UTF8Encoding($false)))
# Một tệp văn bản gộp mọi tệp công khai, để đính kèm khi ứng dụng không nhận .zip. Mỗi phần có SHA256 để đối chiếu với SHA256SUMS.
$gop = Join-Path $OutDir "evidence-lenovo-$stamp.txt"
$parts = @("CFP+ • Evidence Lenovo • $stamp (UTC+7) • gói $Commit", "Mỗi phần nằm giữa ===== BẮT ĐẦU tên ===== và ===== KẾT THÚC tên =====; SHA256 tính trên tệp gốc trong cong-khai.", "")
foreach ($f in @(Get-ChildItem -LiteralPath $Pub -File | Sort-Object { if ($_.Name -eq "SHA256SUMS") { 0 } else { 1 } }, Name)) {
    $parts += "===== BẮT ĐẦU $($f.Name) • sha256 $((Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant()) ====="
    $parts += ([IO.File]::ReadAllText($f.FullName)).TrimEnd()
    $parts += "===== KẾT THÚC $($f.Name) ====="; $parts += ""
}
[IO.File]::WriteAllText($gop, ($parts -join "`n") + "`n", (New-Object Text.UTF8Encoding($false)))
$zip = Join-Path $OutDir "evidence-lenovo-$stamp.zip"
try { Compress-Archive -Path (Join-Path $Pub "*") -DestinationPath $zip -Force } catch { Write-Host "  Không nén được: $($_.Exception.Message)" }

Hdr "KẾT QUẢ"
Write-Host "  Đối chiếu DB      : $($sum.precheck_verdict)"
Write-Host "  Sao lưu + khôi phục: $($sum.backup.verdict) • cổng thử khởi động lại: $(if ($sum.backup.gate_open -eq $true) { 'MỞ khi 87783 xác nhận' } else { 'ĐÓNG' }) • Workflow khôi phục/đang chạy: $($sum.backup.workflows_restored)/$($sum.backup.workflows_live)"
if (@($sum.backup.count_errors).Count) { Write-Host "  count_errors       : $(@($sum.backup.count_errors) -join ' | ')  (KHÔNG tự nới cổng; gửi 87783)" }
Write-Host "  Temporal/Worker    : $(if ($sum.live_untouched) { 'vẫn chạy, không bị đụng' } else { 'CẦN XEM NGAY' })"
if ($moved.Count) { Write-Host "  Chuyển sang riêng  : $(($moved | ForEach-Object { $_.file + ' (' + $_.why + ')' }) -join '; ')" }
Write-Host "  Evidence công khai : $Pub"
Write-Host "  Tệp văn bản gộp    : $gop"
Write-Host ("  SHA256 tệp gộp     : " + (Get-FileHash -LiteralPath $gop -Algorithm SHA256).Hash.ToLowerInvariant())
if (Test-Path -LiteralPath $zip) { Write-Host "  Tệp nén            : $zip"; Write-Host ("  SHA256 tệp nén     : " + (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()) }
Write-Host "  KHÔNG khởi động lại Windows. Chờ 87783 xác nhận Evidence."
try { Stop-Transcript | Out-Null } catch {}
# Mã thoát: 0 khi đối chiếu DB PASS, sao lưu + khôi phục PASS và Temporal/Worker không bị đụng; 1 cho mọi trường hợp khác.
exit $(if ($sum.precheck_verdict -eq "PASS" -and $sum.backup.verdict -ceq "PASS" -and $sum.backup.from_this_run -and $sum.live_untouched) { 0 } else { 1 })
