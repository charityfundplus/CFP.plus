# Kiểm gói cài một lệnh bằng giả lập Task Scheduler và câu trả lời xác nhận (an toàn trên máy đã cài):
# chép thư mục windows sang thư mục tạm và chạy từ đó; mã nguồn thật chỉ được đọc; Evidence ghi vào thư mục tạm.
$ErrorActionPreference = "Stop"
$global:dk = @(); $global:co = @(); $global:traLoi = "CO"
function Get-ScheduledTask { param([string]$TaskName, $ErrorAction) $global:co }
function Register-ScheduledTask { param($TaskName, $Action, $Trigger, $Settings, $Principal, $Description, [switch]$Force)
    if ($Force) { throw "không được dùng -Force" }; $global:dk += [pscustomobject]@{ ten = $TaskName; s = $Settings } }
function Unregister-ScheduledTask { throw "không được gỡ tác vụ" }
function Start-ScheduledTask { throw "không được chạy tác vụ" }
function Stop-Process { throw "không được dừng tiến trình" }
function Restart-Computer { throw "không được khởi động lại máy" }
function New-ScheduledTaskAction { param($Execute, $Argument, $WorkingDirectory) @{ exe = $Execute } }
function New-ScheduledTaskTrigger { param([switch]$AtLogOn, $User) @{} }
function New-ScheduledTaskSettingsSet { param($MultipleInstances, $RestartCount, $ExecutionTimeLimit, [switch]$AllowStartIfOnBatteries, [switch]$DontStopIfGoingOnBatteries, [switch]$Disable) @{ tat = [bool]$Disable; restart = $RestartCount } }
function New-ScheduledTaskPrincipal { param($UserId, $LogonType, $RunLevel) @{} }
function Get-Process { param($ErrorAction) @() }
function Read-Host { param($Prompt) $global:traLoi }
$loi = @()
function Ok($dk, $msg) { if (-not $dk) { $script:loi += $msg; Write-Host "TRUOT: $msg" } else { Write-Host "DAT: $msg" } }
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { "python3" } else { "python" }
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("ml6776-" + [guid]::NewGuid()); $wd = Join-Path $tmp "windows"
New-Item -ItemType Directory -Force $wd | Out-Null
Copy-Item (Join-Path $PSScriptRoot "*.ps1") $wd
$repo = (Resolve-Path (Join-Path $PSScriptRoot "../../..")).Path
$that = Join-Path $PSScriptRoot "lenovo-giam-sat.json"
$vt = if (Test-Path $that) { (Get-FileHash $that).Hash } else { "khong_co" }
$pc = Join-Path $repo "sandbox/temporal-sbt-v2/__pycache__"
$pcTruoc = @(if (Test-Path $pc) { Get-ChildItem $pc | ForEach-Object Name })
$sup = Join-Path $tmp "sup"; New-Item -ItemType Directory -Force (Join-Path $sup "state") | Out-Null
'{"t_utc":"' + (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ") + '","mode":"Observe","status":"GREEN"}' | Set-Content (Join-Path $sup "state/supervisor-heartbeat.json")
$mot = Join-Path $wd "CAI-DAT-MOT-LENH.ps1"
# 1. Trả lời khác CO: dừng, không đăng ký gì
$global:traLoi = "khong"
& $mot -RepoRoot $repo -SupervisorDir $sup -Python $py -EvidenceRoot (Join-Path $tmp "ev1") *> $null
Ok ($global:dk.Count -eq 0) "không xác nhận thì không cài gì"
$t1 = Get-ChildItem -Recurse (Join-Path $tmp "ev1") -Filter tong-ket.json | Get-Content -Raw -Encoding UTF8 | ConvertFrom-Json
Ok ($t1.buoc.xac_nhan -eq "khong") "Evidence ghi đã dừng"
# 1b. Kiểm SHA256 trước khi cài (87783, 0018 bản 2): băm ghim sai hoặc tệp bị sửa thì dừng, không cài gì
$global:traLoi = "CO"
$ghim = (Get-FileHash (Join-Path $repo "sandbox/temporal-sbt-v2/SHA256SUMS") -Algorithm SHA256).Hash.ToLower()
& $mot -RepoRoot $repo -SupervisorDir $sup -Python $py -EvidenceRoot (Join-Path $tmp "ev-sai") -SumsSha256 ("0" * 64) *> $null
Ok ($LASTEXITCODE -eq 4 -and $global:dk.Count -eq 0) "băm ghim sai thì dừng, không cài"
$gia = Join-Path $tmp "repo-gia"; $gv2 = Join-Path $gia "sandbox/temporal-sbt-v2"
New-Item -ItemType Directory -Force $gv2 | Out-Null
Copy-Item -Recurse (Join-Path $repo "sandbox/temporal-sbt-v2/*") $gv2
Add-Content (Join-Path $gv2 "giam_sat.py") "# sửa lén"
& $mot -RepoRoot $gia -SupervisorDir $sup -Python $py -EvidenceRoot (Join-Path $tmp "ev-sua") -SumsSha256 $ghim *> $null
$ts = Get-ChildItem -Recurse (Join-Path $tmp "ev-sua") -Filter tong-ket.json | Get-Content -Raw -Encoding UTF8 | ConvertFrom-Json
Ok ($LASTEXITCODE -eq 4 -and $global:dk.Count -eq 0 -and @($ts.buoc.kiem_goi.sai) -contains "./giam_sat.py") "tệp bị sửa thì dừng, nêu đúng tệp"
# 2. CO: kiểm gói, cài, giám sát, nghiệm thu khô, báo cáo, gom Evidence
# không truyền -SupervisorDir: bộ cài tự đọc thư mục từ tác vụ CFP-Supervisor đã có (giữ nguyên tác vụ đó)
$global:co = @([pscustomobject]@{ TaskName = "CFP-Supervisor"; State = "Running"
    Actions = @([pscustomobject]@{ Execute = "powershell.exe"; Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $sup 'supervisor.ps1')`"" }) })
& $mot -RepoRoot $repo -Python $py -EvidenceRoot (Join-Path $tmp "ev2") -SumsSha256 $ghim *> $null
$tk = Get-ChildItem -Recurse (Join-Path $tmp "ev2") -Filter tong-ket.json | Get-Content -Raw -Encoding UTF8 | ConvertFrom-Json
Ok ($tk.buoc.kiem_goi.ok -eq $true -and $tk.buoc.kiem_goi.ghim -eq $true -and $tk.buoc.kiem_goi.so_tep -gt 30) "gói khớp SHA256 và băm ghim"
Ok ($global:dk.Count -eq 2) "cài 2 tác vụ"
Ok ((@($global:dk | Where-Object ten -eq "CFP-HUB69-Worker"))[0].s.tat -eq $true) "Worker TẮT"
Ok ($tk.buoc.nghiem_thu_kho.dat -eq $true) "nghiệm thu khô một luồng đạt"
Ok ($tk.buoc.giam_sat.ma -eq 0 -and $tk.buoc.bao_cao.ma -eq 0) "giám sát và báo cáo chạy được"
Ok ($tk.buoc.doi_chieu_bon_loi.dat -eq $true) "đối chiếu bốn lỗi Temporal V2 đạt"
Ok ($tk.buoc.thi_diem_team.dat -eq $true -and (@(Get-ChildItem -Recurse (Join-Path $tmp "ev2") -Filter "T-*.json").Count -eq 4)) "thí điểm khô Team trọn vòng đạt, có 4 bản bàn giao"
Ok (@(Get-ChildItem (Join-Path $tmp "cai-dat-ban-ghi") -Filter *.json).Count -eq 1) "có bản ghi cài đặt cho phương án gỡ"
$ds = Get-ChildItem -Recurse -File (Join-Path $tmp "ev2") | ForEach-Object { $_.Name }
Ok (($ds -contains "giam-sat-mot-luot.json") -and ($ds -contains "nghiem-thu-kho-mot-luong.json") -and ($ds -contains "cai-dat-6776.json") -and (@($ds | Where-Object { $_ -like "bao-cao-*.md" }).Count -eq 1)) "Evidence gom đủ trong một thư mục"
$gs = Get-ChildItem -Recurse (Join-Path $tmp "ev2") -Filter giam-sat-mot-luot.json | Get-Content -Raw -Encoding UTF8 | ConvertFrom-Json
Ok ($gs.heartbeat.ok -eq $true) "giám sát đọc đúng heartbeat của Supervisor"
$all = (Get-ChildItem -Recurse -File (Join-Path $tmp "ev2") | Get-Content -Raw -Encoding UTF8) -join "`n"
$lo = @($env:USERNAME, $env:COMPUTERNAME, $env:USER, [Environment]::UserName, [Environment]::MachineName) | Where-Object { $_ -and $_.Length -ge 2 } | Select-Object -Unique
Ok (@($lo | Where-Object { $all -match [regex]::Escape($_) }).Count -eq 0) "Evidence không lộ tên máy, tên người dùng"
Ok (-not $all.Contains($HOME) -and -not $all.Contains($HOME.Replace('\', '\\'))) "Evidence không lộ thư mục cá nhân (cả dạng JSON)"
$pcSau = @(if (Test-Path $pc) { Get-ChildItem $pc | ForEach-Object Name })
Ok (@($pcSau | Where-Object { $pcTruoc -notcontains $_ }).Count -eq 0) "không ghi thêm __pycache__ vào mã nguồn"
$sau = if (Test-Path $that) { (Get-FileHash $that).Hash } else { "khong_co" }
Ok ($sau -eq $vt) "tệp cấu hình thật cạnh script không bị đụng tới"
Remove-Item -Recurse -Force $tmp
if ($loi.Count) { Write-Host "KET QUA: TRUOT $($loi.Count)"; exit 1 } else { Write-Host "KET QUA: DAT"; exit 0 }
