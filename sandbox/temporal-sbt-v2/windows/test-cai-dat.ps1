# Kiểm bộ cài bằng giả lập lệnh Task Scheduler (chạy được trên pwsh Linux/Windows, không đăng ký thật).
$ErrorActionPreference = "Stop"
$global:dk = @(); $global:co = @()
function Get-ScheduledTask { param([string]$TaskName, $ErrorAction) $global:co }
function Register-ScheduledTask { param($TaskName, $Action, $Trigger, $Settings, $Principal, $Description, [switch]$Force)
    if ($Force) { throw "không được dùng -Force" }; $global:dk += [pscustomobject]@{ ten = $TaskName; s = $Settings; a = $Action } }
function Unregister-ScheduledTask { throw "bộ cài không được gỡ tác vụ" }
function Start-ScheduledTask { throw "bộ cài không được chạy tác vụ" }
function New-ScheduledTaskAction { param($Execute, $Argument, $WorkingDirectory) @{ exe = $Execute; arg = $Argument } }
function New-ScheduledTaskTrigger { param([switch]$AtLogOn, $User) @{ logon = [bool]$AtLogOn } }
function New-ScheduledTaskSettingsSet { param($MultipleInstances, $RestartCount, $ExecutionTimeLimit, [switch]$AllowStartIfOnBatteries, [switch]$DontStopIfGoingOnBatteries, [switch]$Disable)
    @{ restart = $RestartCount; tat = [bool]$Disable } }
function New-ScheduledTaskPrincipal { param($UserId, $LogonType, $RunLevel) @{ run = $RunLevel } }
function Get-Process { param($ErrorAction) @() }
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("cd6776-" + [guid]::NewGuid()); New-Item -ItemType Directory $tmp | Out-Null
# An toàn trên máy đã cài: chép bộ cài sang thư mục tạm và chạy từ đó, nên mọi tệp cấu hình chỉ ghi trong thư mục tạm.
# Tệp thật lenovo-giam-sat.json cạnh script (nếu có) không bị ghi hay xoá; cuối test kiểm lại dấu vân tay của nó.
$wd = Join-Path $tmp "windows"; New-Item -ItemType Directory $wd | Out-Null
Copy-Item (Join-Path $PSScriptRoot "cai-dat-lenovo.ps1"), (Join-Path $PSScriptRoot "chay-giam-sat.ps1") $wd
$repo = (Resolve-Path (Join-Path $PSScriptRoot "../../..")).Path
$that = Join-Path $PSScriptRoot "lenovo-giam-sat.json"
$vanTay = if (Test-Path $that) { (Get-FileHash $that -Algorithm SHA256).Hash } else { "khong_co" }
$cai = Join-Path $wd "cai-dat-lenovo.ps1"
$loi = @()
function Ok($dk, $msg) { if (-not $dk) { $script:loi += $msg; Write-Host "TRUOT: $msg" } else { Write-Host "DAT: $msg" } }
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { "python3" } else { "python" }
# 1. Mặc định: chỉ kế hoạch
$global:co = @([pscustomobject]@{ TaskName = "CFP-Supervisor"; State = "Ready"; Actions = "powershell supervisor.ps1" },
               [pscustomobject]@{ TaskName = "CFP6789-Health"; State = "Ready"; Actions = "health.ps1" })
& $cai -RepoRoot $repo -EvidenceRoot (Join-Path $tmp "ev1") -Python $py | Out-Null
$e1 = Get-ChildItem -Recurse (Join-Path $tmp "ev1") -Filter cai-dat-6776.json | Get-Content -Raw -Encoding UTF8 | ConvertFrom-Json
Ok ($global:dk.Count -eq 0) "không -Apply thì không đăng ký gì"
Ok (($e1.ke_hoach | Where-Object viec -eq "se_dang_ky").Count -eq 2) "kế hoạch có 2 tác vụ mới"
Ok ($e1.tac_vu_da_co.Count -eq 2 -and -not $e1.worker_bat -and -not $e1.token) "Evidence ghi tác vụ đã có, Worker tắt, không token"
Ok (-not (Test-Path (Join-Path $wd "lenovo-giam-sat.json"))) "không -Apply thì không ghi cấu hình"
# 2. -Apply: GiamSat bật, Worker TẮT, không tự chạy lại, quyền hạn chế
& $cai -RepoRoot $repo -EvidenceRoot (Join-Path $tmp "ev2") -Python $py -Apply | Out-Null
$gs = $global:dk | Where-Object ten -eq "CFP-HUB69-GiamSat"; $wk = $global:dk | Where-Object ten -eq "CFP-HUB69-Worker"
Ok ($global:dk.Count -eq 2) "-Apply đăng ký đúng 2 tác vụ"
Ok (-not $gs.s.tat -and $gs.s.restart -eq 0) "giám sát bật, không tự chạy lại khi lỗi"
Ok ($wk.s.tat -eq $true) "Worker đăng ký ở trạng thái TẮT"
Ok (Test-Path (Join-Path $wd "lenovo-giam-sat.json")) "-Apply ghi cấu hình giám sát"
$cfgTxt = Get-Content (Join-Path $wd "lenovo-giam-sat.json") -Raw -Encoding UTF8
Ok (-not ($cfgTxt -match "(?i)token|password|secret")) "cấu hình không có bí mật"
$e2txt = Get-ChildItem -Recurse (Join-Path $tmp "ev2") -Filter cai-dat-6776.json | Get-Content -Raw -Encoding UTF8
$lo = @($env:USERNAME, $env:COMPUTERNAME, $env:USER, [Environment]::UserName, [Environment]::MachineName) | Where-Object { $_ -and $_.Length -ge 2 } | Select-Object -Unique
Ok (-not ($e2txt -match '"may"')) "Evidence không có trường tên máy"
Ok (@($lo | Where-Object { $e2txt -match [regex]::Escape($_) }).Count -eq 0) "Evidence không lộ tên máy hay tên người dùng"
Ok (-not $e2txt.Contains($HOME)) "Evidence không lộ thư mục cá nhân"
# 2b. -Apply lần hai: không ghi đè cấu hình đã có
Set-Content -Path (Join-Path $wd "lenovo-giam-sat.json") -Value '{"cua_anh": true}'
$global:dk = @(); $global:co += @([pscustomobject]@{ TaskName = "CFP-HUB69-GiamSat"; State = "Ready"; Actions = "x" },
                                  [pscustomobject]@{ TaskName = "CFP-HUB69-Worker"; State = "Disabled"; Actions = "x" })
& $cai -RepoRoot $repo -EvidenceRoot (Join-Path $tmp "ev2b") -Python $py -Apply | Out-Null
Ok ((Get-Content (Join-Path $wd "lenovo-giam-sat.json") -Raw -Encoding UTF8) -match "cua_anh") "không ghi đè lenovo-giam-sat.json đã có"
Ok (Test-Path (Join-Path $wd "lenovo-giam-sat.moi.json")) "ghi bản mới cạnh đó để so"
Ok ($global:dk.Count -eq 0) "chạy lại khi đã cài: không đăng ký thêm gì"
Remove-Item (Join-Path $wd "lenovo-giam-sat.json"), (Join-Path $wd "lenovo-giam-sat.moi.json")
$global:co = @($global:co | Where-Object { $_.TaskName -notlike "CFP-HUB69-*" })
# 3. Đã có tác vụ cùng tên: bỏ qua, không trùng
$global:dk = @(); $global:co += [pscustomobject]@{ TaskName = "CFP-HUB69-GiamSat"; State = "Ready"; Actions = "x" }
& $cai -RepoRoot $repo -EvidenceRoot (Join-Path $tmp "ev3") -Python $py -Apply | Out-Null
Ok ($global:dk.Count -eq 1 -and $global:dk[0].ten -eq "CFP-HUB69-Worker") "tác vụ đã có thì bỏ qua, không tạo trùng"
Remove-Item (Join-Path $wd "lenovo-giam-sat.json") -ErrorAction SilentlyContinue
$sau = if (Test-Path $that) { (Get-FileHash $that -Algorithm SHA256).Hash } else { "khong_co" }
Ok ($sau -eq $vanTay) "tệp cấu hình thật cạnh script không bị đụng tới"
Remove-Item -Recurse -Force $tmp
if ($loi.Count) { Write-Host "KET QUA: TRUOT $($loi.Count)"; exit 1 } else { Write-Host "KET QUA: DAT"; exit 0 }
