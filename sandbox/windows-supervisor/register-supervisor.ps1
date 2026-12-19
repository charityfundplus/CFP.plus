# CFP+ • Đăng ký Supervisor chạy nền bằng Task Scheduler (không cửa sổ, không phụ thuộc PowerShell đang mở)
# Mặc định CHỈ IN kế hoạch. -Apply để đăng ký. -Remove -Apply để gỡ đúng tác vụ này (không xoá dữ liệu).
# v0.4.2.3 (87783, trước nghiệm thu): -KhongTuChayLai bỏ nhịp gác 5 phút và RestartCount, nên Task Scheduler KHÔNG tự chạy lại
#   Supervisor khi nó dừng; chỉ chạy khi máy khởi động (S4U) và khi đăng nhập. Mặc định cũ giữ nguyên khi không có cờ này.
# Không đụng tác vụ cũ đang chạy Run.ps1. Tắt tác vụ cũ là bước riêng, do người vận hành làm sau khi Observe ổn định.
param(
    [string]$TaskName = "CFP-Supervisor",
    [string]$Config = (Join-Path $PSScriptRoot "supervisor.json"),
    [ValidateSet("Observe", "Enforce")][string]$Mode = "Observe",
    [ValidateSet("S4U", "Interactive")][string]$Logon = "S4U",
    [switch]$Apply, [switch]$Remove, [switch]$KhongTuChayLai
)
$ps = (Get-Command powershell.exe).Source
$script = Join-Path $PSScriptRoot "supervisor.ps1"
$arg = "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`" -Config `"$Config`" -Mode $Mode"
$user = "$env:USERDOMAIN\$env:USERNAME"

if ($Remove) {
    if ($Apply) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false; Write-Host "Đã gỡ $TaskName" } else { Write-Host "Sẽ gỡ $TaskName (thêm -Apply)" }
    return
}

$action = New-ScheduledTaskAction -Execute $ps -Argument $arg -WorkingDirectory $PSScriptRoot
# Ba trình kích hoạt: khi khởi động máy, khi đăng nhập, và nhịp gác mỗi 5 phút (tự hồi sinh nếu Supervisor chết).
$triggers = @()
if ($Logon -eq "S4U") { $triggers += New-ScheduledTaskTrigger -AtStartup }   # Interactive không chạy được trước khi đăng nhập
$triggers += New-ScheduledTaskTrigger -AtLogOn -User $user
if (-not $KhongTuChayLai) { $triggers += New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5) }
# IgnoreNew + mutex trong supervisor.ps1 = không bao giờ có hai Supervisor. Không giới hạn thời gian. Tự chạy lại khi lỗi.
$setArgs = @{ MultipleInstances = "IgnoreNew"; ExecutionTimeLimit = ([TimeSpan]::Zero); StartWhenAvailable = $true
    AllowStartIfOnBatteries = $true; DontStopIfGoingOnBatteries = $true; DontStopOnIdleEnd = $true }
if (-not $KhongTuChayLai) { $setArgs.RestartCount = 999; $setArgs.RestartInterval = (New-TimeSpan -Minutes 1) }
$settings = New-ScheduledTaskSettingsSet @setArgs
# S4U = "Chạy dù người dùng có đăng nhập hay không", không lưu mật khẩu, KHÔNG có cửa sổ console để bị đóng → hết 0xC000013A.
# Interactive = dự phòng khi S4U bị từ chối; vẫn chạy ẩn nhưng sẽ dừng khi đăng xuất.
$principal = if ($Logon -eq "S4U") { New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Limited }
             else { New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited }

Write-Host "Tác vụ  : $TaskName ($Logon, $Mode)"
Write-Host "Lệnh    : $ps $arg"
if ($KhongTuChayLai) { Write-Host "Kích hoạt: $(if ($Logon -eq 'S4U') { 'AtStartup • ' })AtLogOn | MultipleInstances=IgnoreNew | ExecutionTimeLimit=0 | KHÔNG tự chạy lại (không nhịp gác 5 phút, không RestartCount)" }
else { Write-Host "Kích hoạt: AtStartup • AtLogOn • mỗi 5 phút | MultipleInstances=IgnoreNew | ExecutionTimeLimit=0 | RestartCount=999/1 phút" }
if (-not $Apply) { Write-Host "Chưa thay đổi gì. Thêm -Apply để đăng ký."; return }
# v0.2: trước khi ghi đè (-Force), xuất bản XML của tác vụ cùng tên đang có để có thể quay lại; không xoá gì.
$old = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($old) {
    $bkDir = Join-Path $PSScriptRoot "task-backups"; New-Item -ItemType Directory -Force -Path $bkDir | Out-Null
    $bk = Join-Path $bkDir ("$TaskName-" + (Get-Date).ToUniversalTime().AddHours(7).ToString("yyyyMMdd-HHmmss") + ".xml")
    Export-ScheduledTask -TaskName $TaskName -TaskPath $old.TaskPath | Set-Content -Path $bk -Encoding UTF8
    Write-Host "Đã lưu bản cũ: $bk"
}
try {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers -Settings $settings -Principal $principal `
        -Description "CFP+ 6776 • Supervisor • SANDBOX" -Force -ErrorAction Stop | Out-Null
    Write-Host "Đã đăng ký $TaskName."
    $reg = Get-ScheduledTask -TaskName $TaskName
    Write-Host ("  Chế độ: {0} • RestartCount {1} • số kích hoạt {2}" -f $Mode, $reg.Settings.RestartCount, @($reg.Triggers).Count)
    foreach ($tr in $reg.Triggers) { Write-Host ("  Kích hoạt: {0} • lặp {1} • trong {2}" -f $tr.CimClass.CimClassName, $tr.Repetition.Interval, $(if ($tr.Repetition.Duration) { $tr.Repetition.Duration } else { "vô hạn" })) }
} catch {
    Write-Host "Đăng ký thất bại: $($_.Exception.Message)"
    if ($Logon -eq "S4U") { Write-Host "S4U và trình kích hoạt AtStartup thường cần PowerShell 'Run as administrator'. Có thể chạy lại bằng quyền quản trị, hoặc dùng -Logon Interactive làm dự phòng (khi đó bỏ AtStartup)." }
}
