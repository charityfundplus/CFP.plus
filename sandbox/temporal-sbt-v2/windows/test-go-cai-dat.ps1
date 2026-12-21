# Kiểm phương án phục hồi bằng giả lập Task Scheduler (an toàn trên máy đã cài): cài trong thư mục tạm rồi gỡ về trạng
# thái cũ. Chỉ tác vụ do bộ cài tạo bị tắt hoặc gỡ; tác vụ có từ trước giữ nguyên; tệp cấu hình được cất, không xóa.
$ErrorActionPreference = "Stop"
$global:co = @(
    [pscustomobject]@{ TaskName = "CFP-Supervisor"; State = "Running"; Description = "Supervisor 0.4"; Actions = @() },
    [pscustomobject]@{ TaskName = "CFP6789-Health"; State = "Ready"; Description = "CFP 6789"; Actions = @() })
$global:goi = @()
function Get-ScheduledTask { param([string]$TaskName, $ErrorAction) $global:co }
function Register-ScheduledTask { param($TaskName, $Action, $Trigger, $Settings, $Principal, $Description, [switch]$Force)
    if ($Force) { throw "không được dùng -Force" }
    $global:co += [pscustomobject]@{ TaskName = $TaskName; State = $(if ($Settings.tat) { "Disabled" } else { "Running" }); Description = $Description; Actions = @() } }
function Disable-ScheduledTask { param($TaskName) $global:goi += "tat:$TaskName"; ($global:co | Where-Object TaskName -eq $TaskName).State = "Disabled" }
function Stop-ScheduledTask { param($TaskName) $global:goi += "dung:$TaskName"; ($global:co | Where-Object TaskName -eq $TaskName).State = "Ready" }
function Unregister-ScheduledTask { param($TaskName, $Confirm) $global:goi += "go:$TaskName"; $global:co = @($global:co | Where-Object TaskName -ne $TaskName) }
function Start-ScheduledTask { throw "không được chạy tác vụ" }
function Stop-Process { throw "không được dừng tiến trình" }
function Restart-Computer { throw "không được khởi động lại máy" }
function New-ScheduledTaskAction { param($Execute, $Argument, $WorkingDirectory) @{} }
function New-ScheduledTaskTrigger { param([switch]$AtLogOn, $User) @{} }
function New-ScheduledTaskSettingsSet { param($MultipleInstances, $RestartCount, $ExecutionTimeLimit, [switch]$AllowStartIfOnBatteries, [switch]$DontStopIfGoingOnBatteries, [switch]$Disable) @{ tat = [bool]$Disable } }
function New-ScheduledTaskPrincipal { param($UserId, $LogonType, $RunLevel) @{} }
function Get-Process { param($ErrorAction) @() }
$loi = @()
function Ok($dk, $msg) { if (-not $dk) { $script:loi += $msg; Write-Host "TRUOT: $msg" } else { Write-Host "DAT: $msg" } }
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("go6776-" + [guid]::NewGuid()); $wd = Join-Path $tmp "windows"
New-Item -ItemType Directory -Force $wd | Out-Null
Copy-Item (Join-Path $PSScriptRoot "*.ps1") $wd
$repo = (Resolve-Path (Join-Path $PSScriptRoot "../../..")).Path
$evr = Join-Path $tmp "ev"
& (Join-Path $wd "cai-dat-lenovo.ps1") -RepoRoot $repo -EvidenceRoot $evr -Python python3 -Apply | Out-Null
$bg = @(Get-ChildItem -File (Join-Path $tmp "cai-dat-ban-ghi"))
Ok ($bg.Count -eq 1) "bộ cài -Apply ghi bản ghi cài đặt"
$b = Get-Content $bg[0].FullName -Raw -Encoding UTF8 | ConvertFrom-Json
Ok ((@($b.tac_vu_tao) -join ",") -eq "CFP-HUB69-GiamSat,CFP-HUB69-Worker") "bản ghi chỉ có 2 tác vụ do bộ cài tạo"
$cfg = Join-Path $wd "lenovo-giam-sat.json"
Ok ((Test-Path $cfg) -and (@($b.tep_tao) -contains $cfg)) "bản ghi có tệp cấu hình do bộ cài tạo"
$truoc = ($global:co | ForEach-Object { "$($_.TaskName)=$($_.State)" }) -join ";"
# 1. Mặc định: chỉ in kế hoạch
& (Join-Path $wd "GO-CAI-DAT.ps1") -EvidenceRoot $evr | Out-Null
Ok ($global:goi.Count -eq 0 -and (Test-Path $cfg) -and (($global:co | ForEach-Object { "$($_.TaskName)=$($_.State)" }) -join ";") -eq $truoc) "không -Apply thì không đổi gì"
# 2. -Apply: tắt đúng 2 tác vụ của bộ cài, dừng phiên giám sát đang chạy, cất cấu hình
& (Join-Path $wd "GO-CAI-DAT.ps1") -EvidenceRoot $evr -Apply | Out-Null
Ok ((($global:goi | Sort-Object) -join ",") -eq "dung:CFP-HUB69-GiamSat,tat:CFP-HUB69-GiamSat,tat:CFP-HUB69-Worker") "-Apply chỉ tắt 2 tác vụ của bộ cài"
Ok ((($global:co | Where-Object TaskName -eq "CFP-Supervisor").State -eq "Running") -and (($global:co | Where-Object TaskName -eq "CFP6789-Health").State -eq "Ready")) "tác vụ có từ trước giữ nguyên"
Ok ((-not (Test-Path $cfg)) -and (@(Get-ChildItem $wd -Filter "lenovo-giam-sat.json.go-*.bak").Count -eq 1)) "cấu hình được cất thành .bak, không xóa"
# 3. -Apply -GoHan: gỡ hẳn 2 tác vụ của bộ cài, máy về đúng danh sách tác vụ trước khi cài
$global:goi = @()
& (Join-Path $wd "GO-CAI-DAT.ps1") -EvidenceRoot $evr -Apply -GoHan | Out-Null
Ok ((($global:goi | Where-Object { $_ -like "go:*" } | Sort-Object) -join ",") -eq "go:CFP-HUB69-GiamSat,go:CFP-HUB69-Worker") "-GoHan gỡ đúng 2 tác vụ"
Ok ((($global:co | ForEach-Object TaskName | Sort-Object) -join ",") -eq "CFP-Supervisor,CFP6789-Health") "danh sách tác vụ về như trước khi cài"
# 4. Tác vụ trùng tên nhưng không phải của bộ cài thì không đụng
$global:co += [pscustomobject]@{ TaskName = "CFP-HUB69-GiamSat"; State = "Running"; Description = "do người khác tạo"; Actions = @() }
$global:goi = @()
& (Join-Path $wd "GO-CAI-DAT.ps1") -EvidenceRoot $evr -Apply -GoHan | Out-Null
Ok ($global:goi.Count -eq 0) "tác vụ trùng tên nhưng khác mô tả thì không đụng"
$ev = (Get-ChildItem -Recurse -File $evr -Filter go-cai-dat-6776.json | Get-Content -Raw -Encoding UTF8) -join "`n"
Ok (-not $ev.Contains($HOME)) "Evidence không lộ thư mục cá nhân"
Remove-Item -Recurse -Force $tmp
if ($loi.Count) { Write-Host "KET QUA: TRUOT $($loi.Count)"; exit 1 } else { Write-Host "KET QUA: DAT"; exit 0 }
