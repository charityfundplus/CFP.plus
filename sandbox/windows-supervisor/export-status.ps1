# CFP+ • Xuất trạng thái Lenovo cho Diễn đàn 3374 / Link Mẫu 505 / Gateway 3.0 • CHỈ ĐỌC • 6776
# Đọc supervisor-heartbeat.json, LAST_RESTORE_TEST.json và Evidence kiểm chứng phục hồi gần nhất,
# ghi status-lenovo.md (dán vào Diễn đàn) và status-lenovo.json (để Gateway đọc khi đã có endpoint được duyệt).
# Không gửi gì lên mạng, không dùng token. Đẩy lên Gateway là bước riêng, cần đặc tả endpoint + Human Governance duyệt.
param(
    [string]$Config = (Join-Path $PSScriptRoot "supervisor.json"),
    [string]$BackupRoot = "C:\Users\ai69\AppData\Local\CFP-HUB69\backups"
)
$ErrorActionPreference = "Stop"
$cfg = Get-Content -Raw -Encoding UTF8 $Config | ConvertFrom-Json
$sd = $cfg.state_dir
$hbFile = Join-Path $sd "supervisor-heartbeat.json"
$hb = if (Test-Path $hbFile) { Get-Content -Raw -Encoding UTF8 $hbFile | ConvertFrom-Json } else { $null }
$age = if ($hb) { [int]((Get-Date).ToUniversalTime() - ([datetime]$hb.t_utc).ToUniversalTime()).TotalSeconds } else { $null }
$last = Join-Path $BackupRoot "LAST_RESTORE_TEST.json"
$bk = if (Test-Path $last) { Get-Content -Raw -Encoding UTF8 $last | ConvertFrom-Json } else { $null }
$rec = @(Get-ChildItem (Join-Path $sd "evidence") -Filter "recovery-*.json" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | ForEach-Object {
    $j = Get-Content -Raw -Encoding UTF8 $_.FullName | ConvertFrom-Json
    [ordered]@{ scenario = "$($j.scenario)$(if ($j.scenario -eq 'Reboot') { '/' + $j.phase })"; t_utc7 = $j.t_utc7; verdict = $j.verdict; sha256 = (Get-FileHash $_.FullName -Algorithm SHA256).Hash }
} | Group-Object { $_.scenario } | ForEach-Object { $_.Group[0] })
$now7 = (Get-Date).ToUniversalTime().AddHours(7).ToString("yyyy-MM-dd HH:mm")
$state = if (-not $hb) { "CHƯA CÓ HEARTBEAT" } elseif ($age -gt 300) { "SUPERVISOR IM LẶNG $age giây" } else { "ĐANG CHẠY" }
$out = [ordered]@{ schema = "cfp-lenovo-status/1"; generated_utc7 = $now7; host = $env:COMPUTERNAME; supervisor = $state; heartbeat_age_sec = $age
    mode = $(if ($hb) { $hb.mode }); paused = $(if ($hb) { $hb.paused }); unit_status = $(if ($hb) { $hb.status }); id_so = $(if ($hb) { $hb.id_so }); escalations = $(if ($hb) { $hb.escalations }); components = $(if ($hb) { $hb.components })
    backup_restore = $bk; recovery_tests = $rec; gateway_write = $false; self_ack = $false; production = "NO GO" }
$out | ConvertTo-Json -Depth 8 | Set-Content -Path (Join-Path $sd "status-lenovo.json") -Encoding UTF8
$lines = @("505 • Trạng thái Windows Lenovo • $now7 UTC+7", "", ("- Supervisor: $state" + $(if ($hb) { " (chế độ $($hb.mode)$(if ($hb.paused) { ', đang tạm dừng' })$(if ($hb.status) { ', mức ' + $hb.status })$(if ($hb.id_so) { ', ID Số ' + $hb.id_so }))" })))
if ($hb -and @($hb.escalations).Count -gt 0) { $lines += "- Cần người vận hành: " + ((@($hb.escalations) | ForEach-Object { "$($_.component): $($_.reason)" }) -join "; ") }
if ($hb) { foreach ($p in $hb.components.PSObject.Properties) { $c = $p.Value; $lines += "- $($p.Name): " + $(if ($c.count -ge 1) { "sống, PID $(@($c.pids) -join ',')" } else { "KHÔNG CHẠY" }) + $(if ($c.action) { " • $($c.action)" }) + $(if ($c.heartbeat_stale) { " • heartbeat cũ $($c.heartbeat_age_sec) giây" }) } }
$lines += "- Sao lưu + khôi phục thử: " + $(if ($bk) { "$($bk.verdict) lúc $($bk.t_utc7), cổng khởi động lại " + $(if ($bk.gate_open -eq $true) { "mở" } else { "đóng" }) + ", SHA256 $($bk.sha256.Substring(0,12))…" } else { "chưa chạy" })
foreach ($r in $rec) { $lines += "- Kiểm phục hồi $($r.scenario): $($r.verdict) lúc $($r.t_utc7), SHA256 $($r.sha256.Substring(0,12))…" }
$lines += "", "87783 kiểm chứng độc lập • 686 lưu Evidence • Không tự ACK • SANDBOX PRACTICE GO • PRODUCTION NO GO"
Set-Content -Path (Join-Path $sd "status-lenovo.md") -Value ($lines -join "`r`n") -Encoding UTF8
$lines | ForEach-Object { Write-Host $_ }
