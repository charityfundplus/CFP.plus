# Kiểm CHAY-PHAN-THIEU.ps1 bằng giả lập (an toàn trên máy đã cài): không cài lại, không đăng ký, không dừng hay chạy
# tác vụ nào; nghiệm thu khô chạy bằng Python chỉ định; Render ngủ lần đầu rồi trả lời; kế hoạch S4U chỉ in, không -Apply.
$ErrorActionPreference = "Stop"
$global:goi = @(); $global:lanRender = 0
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("pt6776-" + [guid]::NewGuid())
$sup = Join-Path $tmp "sup"; New-Item -ItemType Directory -Force (Join-Path $sup "state") | Out-Null
'{"mode":"Observe"}' | Set-Content (Join-Path $sup "state/supervisor-heartbeat.json")
'Write-Host "KE HOACH S4U"; if ($args -contains "-Apply") { throw "khong duoc -Apply" }' | Set-Content (Join-Path $sup "register-supervisor.ps1")
$global:co = @(
    [pscustomobject]@{ TaskName = "CFP-Supervisor"; TaskPath = "\"; State = "Running"; Settings = [pscustomobject]@{ Enabled = $true }; Principal = [pscustomobject]@{ LogonType = "Interactive" }
        Actions = @([pscustomobject]@{ Arguments = "-NoProfile -WindowStyle Hidden -File `"$(Join-Path $sup 'supervisor.ps1')`" -Mode Observe" }) },
    [pscustomobject]@{ TaskName = "CFP-HUB69-Worker"; State = "Disabled"; Settings = [pscustomobject]@{ Enabled = $false }; Principal = [pscustomobject]@{ LogonType = "Interactive" }; Actions = @() },
    [pscustomobject]@{ TaskName = "CFP-HUB69-GiamSat"; State = "Ready"; Settings = [pscustomobject]@{ Enabled = $true }; Principal = [pscustomobject]@{ LogonType = "Interactive" }; Actions = @() })
function Get-ScheduledTask { param([string]$TaskName, $ErrorAction) if ($TaskName) { $global:co | Where-Object TaskName -eq $TaskName } else { $global:co } }
function Get-ScheduledTaskInfo { param([Parameter(ValueFromPipeline = $true)]$InputObject) process { [pscustomobject]@{ LastRunTime = "2026-12-21 04:00"; LastTaskResult = 0 } } }
function Get-CimInstance { param($ClassName, $ErrorAction) @([pscustomobject]@{ CommandLine = "python.exe giam_sat.py --chu-ky 10" }) }
function Invoke-RestMethod { param($Uri, $TimeoutSec) $global:lanRender++; if ($global:lanRender -eq 1) { throw "The operation has timed out." }; [pscustomobject]@{ ok = $true; build = "9426fb8" } }
function powershell.exe { $global:goi += "powershell.exe " + ($args -join " "); & (Join-Path $sup "register-supervisor.ps1") @args }
foreach ($c in "Register-ScheduledTask", "Unregister-ScheduledTask", "Set-ScheduledTask", "Start-ScheduledTask", "Stop-ScheduledTask", "Disable-ScheduledTask", "Enable-ScheduledTask", "Stop-Process", "Start-Process", "Restart-Computer") {
    Set-Item -Path "function:global:$c" -Value ([scriptblock]::Create("throw 'không được gọi $c'"))
}
$loi = @()
function Ok($dk, $msg) { if (-not $dk) { $script:loi += $msg; Write-Host "TRUOT: $msg" } else { Write-Host "DAT: $msg" } }
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { "python3" } else { "python" }
$repo = (Resolve-Path (Join-Path $PSScriptRoot "../../..")).Path
$evr = Join-Path $tmp "ev"
& (Join-Path $PSScriptRoot "CHAY-PHAN-THIEU.ps1") -RepoRoot $repo -Python $py -PythonBackend $py -EvidenceRoot $evr *> $null
$ma = $LASTEXITCODE
$tk = Get-ChildItem -Recurse $evr -Filter tong-ket.json | Get-Content -Raw -Encoding UTF8 | ConvertFrom-Json
Ok ($ma -eq 0 -and $tk.dat -eq $true) "phần còn thiếu đạt (mã 0)"
Ok ($tk.buoc.nghiem_thu_kho.dat -and $tk.buoc.doi_chieu_bon_loi.dat -and $tk.buoc.thi_diem_team.dat) "nghiệm thu khô, bốn lỗi, thí điểm Team đều đạt"
Ok ($tk.cai_lai -eq $false -and $tk.sua_tac_vu -eq $false) "không cài lại, không sửa tác vụ"
Ok ($tk.buoc.render.ok -eq $true -and @($tk.buoc.render.lan_thu).Count -eq 2) "Render ngủ lần đầu thì thử lại và ghi đủ các lần"
Ok ($tk.buoc.worker.tat -eq $true -and $tk.buoc.worker.tien_trinh -eq 0) "Worker tắt: tác vụ tắt, không có tiến trình Worker"
Ok ($tk.buoc.supervisor.cua_so_an -eq $true -and $tk.buoc.supervisor.chay_nen_khi_chua_dang_nhap -eq $false) "đọc đúng Supervisor (ẩn cửa sổ, Interactive)"
Ok ((@($global:goi | Where-Object { $_ -match "-Apply" }).Count -eq 0) -and ($global:goi.Count -eq 1)) "kế hoạch S4U chỉ in, không -Apply"
$ds = Get-ChildItem -Recurse -File $evr | ForEach-Object Name
Ok (($ds -contains "nghiem-thu-kho.log") -and ($ds -contains "ke-hoach-supervisor-s4u.txt") -and ($ds -contains "thi-diem-team.json")) "Evidence có nhật ký từng bước và kế hoạch S4U"
$all = (Get-ChildItem -Recurse -File $evr | Get-Content -Raw -Encoding UTF8) -join "`n"
Ok (-not $all.Contains($HOME)) "Evidence không lộ thư mục cá nhân"
Ok ((@($tk.buoc.tac_vu_cfp).Count -eq 3) -and ($tk.buoc.supervisor.tac_vu_ten -eq "CFP-Supervisor") -and ($null -ne $tk.buoc.supervisor.heartbeat_giay)) "liệt kê tác vụ CFP, tìm đúng Supervisor và heartbeat"
Ok (($ds -contains "giam-sat-mot-luot.json") -and $tk.buoc.giam_sat_mot_luot.heartbeat_dir_dat) "giám sát một lượt chạy với thư mục heartbeat tìm được"
# 2. Không có tác vụ CFP-Supervisor (Lenovo 21/12 04:09Z): báo rõ, tìm heartbeat trong %LOCALAPPDATA%\CFP-HUB69, không đăng ký
$global:co = @($global:co | Where-Object TaskName -ne "CFP-Supervisor"); $global:goi = @(); $global:lanRender = 0
# Lenovo 21/12 04:31Z: có tác vụ pilot Temporal cũ chạy Run.ps1; không được nhận nhầm là Supervisor
$global:co += [pscustomobject]@{ TaskName = "CFP505 Temporal Pilot"; TaskPath = "\"; State = "Ready"; Settings = [pscustomobject]@{ Enabled = $true }; Principal = [pscustomobject]@{ LogonType = "Interactive" }
    Actions = @([pscustomobject]@{ Execute = "powershell.exe"; Arguments = "-NoProfile -File `"C:\x\Temporal\Pilot505\Run.ps1`"" }) }
$cu = $env:LOCALAPPDATA; $env:LOCALAPPDATA = Join-Path $tmp "lad"
New-Item -ItemType Directory -Force (Join-Path $env:LOCALAPPDATA "CFP-HUB69/sup-cu/state") | Out-Null
'{"mode":"Observe"}' | Set-Content (Join-Path $env:LOCALAPPDATA "CFP-HUB69/sup-cu/state/supervisor-heartbeat.json")
try { & (Join-Path $PSScriptRoot "CHAY-PHAN-THIEU.ps1") -RepoRoot $repo -Python $py -PythonBackend $py -EvidenceRoot (Join-Path $tmp "ev2") *> $null }
finally { $env:LOCALAPPDATA = $cu }
$t2 = Get-ChildItem -Recurse (Join-Path $tmp "ev2") -Filter tong-ket.json | Get-Content -Raw -Encoding UTF8 | ConvertFrom-Json
Ok (($t2.buoc.supervisor.tac_vu.co -eq $false) -and ($t2.buoc.supervisor.ke_hoach_s4u -match "a95fa9e") -and ($global:goi.Count -eq 0)) "không có tác vụ Supervisor: báo bước a95fa9e còn chờ, không đăng ký"
Ok ((@($t2.buoc.supervisor.heartbeat_tep).Count -eq 1) -and $t2.buoc.giam_sat_mot_luot.heartbeat_dir_dat) "tìm được heartbeat trong thư mục CFP-HUB69"
Ok (($t2.buoc.supervisor.tac_vu_ten -eq "") -and (@($t2.buoc.temporal_pilot).Count -eq 1) -and ($t2.buoc.temporal_pilot[0].ten -eq "CFP505 Temporal Pilot")) "tác vụ Run.ps1 (pilot Temporal) báo riêng, không nhận là Supervisor"
Ok ($t2.buoc.giam_sat_mot_luot.backend_src_dat -and ($t2.buoc.giam_sat_mot_luot.backend_src_nguon -eq "worktree") -and ($t2.buoc.backend_local.thu_muc_co -eq $false)) "không có Backend cài sẵn: giám sát so phiên bản bằng Backend của worktree"
Remove-Item -Recurse -Force $tmp
if ($loi.Count) { Write-Host "KET QUA: TRUOT $($loi.Count)"; exit 1 } else { Write-Host "KET QUA: DAT"; exit 0 }
