# CFP+ 6776 • Đưa Lenovo về trạng thái trước khi cài (phương án phục hồi) • 21/12/2026 • SANDBOX
# Chỉ đụng những gì bản ghi cài đặt nói là do bộ cài 6776 TẠO RA, và chỉ tác vụ có mô tả "CFP+ 6776 SANDBOX Observe".
# Không đụng tác vụ đã có từ trước (CFP-Supervisor, CFP6789-Health, CFP6789-Backup, ...), không đổi nhánh, không khởi động
# lại máy, không xóa dữ liệu: tệp cấu hình do bộ cài tạo được đổi tên thành .go-<thời gian>.bak, Evidence giữ nguyên.
#   Mặc định: chỉ IN RA kế hoạch, không đổi gì.
#   -Apply  : tắt (Disable) các tác vụ đó, dừng phiên giám sát CFP-HUB69-GiamSat nếu đang chạy, cất tệp cấu hình.
#   -GoHan  : (cùng -Apply) gỡ đăng ký hẳn các tác vụ đó, máy về đúng như trước khi cài.
param([string]$BanGhi, [string]$EvidenceRoot, [switch]$Apply, [switch]$GoHan)
$ErrorActionPreference = "Stop"
$local = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $HOME ".local" }
if (-not $EvidenceRoot) { $EvidenceRoot = Join-Path $local "CFP-HUB69/giao-lenovo-evidence" }
function An([string]$s) {
    if (-not $s) { return $s }
    foreach ($p in @(@($env:LOCALAPPDATA, "%LOCALAPPDATA%"), @($env:APPDATA, "%APPDATA%"), @($env:USERPROFILE, "%USERPROFILE%"), @($HOME, "%USERPROFILE%"))) {
        if ($p[0]) { $s = $s.Replace($p[0].Replace('\', '\\'), $p[1]).Replace($p[0].Replace('\', '/'), $p[1]).Replace($p[0], $p[1]) } }
    foreach ($t in @($env:USERNAME, $env:COMPUTERNAME, $env:USERDOMAIN)) { if ($t -and $t.Length -ge 2) { $s = $s -ireplace [regex]::Escape($t), "<an>" } }
    return $s
}
if (-not $BanGhi) {   # bản ghi mới nhất
    $d = Join-Path (Split-Path $EvidenceRoot) "cai-dat-ban-ghi"
    $BanGhi = @(Get-ChildItem -File -Filter *.json $d -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1 | ForEach-Object FullName)[0]
}
if (-not $BanGhi -or -not (Test-Path $BanGhi)) { Write-Host "Không có bản ghi cài đặt: bộ cài chưa từng chạy -Apply trên máy này. Không làm gì."; exit 0 }
$bg = [IO.File]::ReadAllText($BanGhi, [Text.Encoding]::UTF8) | ConvertFrom-Json
$ev = [ordered]@{ schema = "cfp-go-cai-dat-6776/1"; t_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    apply = [bool]$Apply; go_han = [bool]($Apply -and $GoHan); ban_ghi = (An $BanGhi); tac_vu = @(); tep = @() }
$co = @(Get-ScheduledTask -ErrorAction SilentlyContinue)
foreach ($ten in @($bg.tac_vu_tao)) {
    $t = @($co | Where-Object { $_.TaskName -eq $ten })[0]
    if (-not $t) { $ev.tac_vu += [ordered]@{ ten = $ten; viec = "khong_con" }; continue }
    if ([string]$t.Description -ne $bg.mo_ta_tac_vu) { $ev.tac_vu += [ordered]@{ ten = $ten; viec = "bo_qua_khong_phai_cua_bo_cai" }; continue }
    if (@($bg.tac_vu_da_co_truoc) -contains $ten) { $ev.tac_vu += [ordered]@{ ten = $ten; viec = "bo_qua_da_co_truoc_khi_cai" }; continue }
    if (-not $Apply) { $ev.tac_vu += [ordered]@{ ten = $ten; viec = $(if ($GoHan) { "se_go" } else { "se_tat" }); trang_thai = [string]$t.State }; continue }
    if ([string]$t.State -eq "Running" -and $ten -eq "CFP-HUB69-GiamSat") { Stop-ScheduledTask -TaskName $ten }   # chỉ phiên giám sát do bộ cài tạo
    Disable-ScheduledTask -TaskName $ten | Out-Null
    if ($GoHan) { Unregister-ScheduledTask -TaskName $ten -Confirm:$false; $ev.tac_vu += [ordered]@{ ten = $ten; viec = "da_go" } }
    else { $ev.tac_vu += [ordered]@{ ten = $ten; viec = "da_tat" } }
}
$tg = (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss-fff")
foreach ($f in @($bg.tep_tao)) {
    if (-not $f -or -not (Test-Path $f)) { $ev.tep += [ordered]@{ tep = (An $f); viec = "khong_con" }; continue }
    if (-not $Apply) { $ev.tep += [ordered]@{ tep = (An $f); viec = "se_cat" }; continue }
    Rename-Item -Path $f -NewName ((Split-Path $f -Leaf) + ".go-$tg.bak")
    $ev.tep += [ordered]@{ tep = (An $f); viec = "da_cat" }
}
$dir = Join-Path $EvidenceRoot ("$tg-go-cai-dat/cong-khai")
New-Item -ItemType Directory -Force -Path $dir | Out-Null
[IO.File]::WriteAllText((Join-Path $dir "go-cai-dat-6776.json"), (An ($ev | ConvertTo-Json -Depth 5)), (New-Object Text.UTF8Encoding $false))
foreach ($k in $ev.tac_vu) { Write-Host ("{0}: {1}" -f $k.ten, $k.viec) }
foreach ($k in $ev.tep) { Write-Host ("{0}: {1}" -f $k.tep, $k.viec) }
if (-not $Apply) { Write-Host "Chưa thay đổi gì. Thêm -Apply để tắt, thêm cả -Apply -GoHan để gỡ hẳn." }
Write-Host "Evidence: $(An $dir)"
