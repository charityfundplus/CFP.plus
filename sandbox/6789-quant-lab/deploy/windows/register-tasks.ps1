# Đăng ký tác vụ Windows Task Scheduler cho người dùng hiện tại (không cần quyền quản trị):
#   CFP6789-Health  : mỗi giờ chạy health.ps1 (báo cáo theo giờ, ghi logs\lab-YYYYMMDD.jsonl)
#   CFP6789-Backup  : mỗi ngày 23:30 chạy backup.ps1
# Mặc định chỉ IN RA kế hoạch. Thêm -Apply để thực sự đăng ký. -Remove để gỡ (chỉ gỡ tác vụ, không xoá dữ liệu).
param([string]$InstallRoot, [switch]$Apply, [switch]$Remove)
. (Join-Path $PSScriptRoot 'common.ps1')
$root = Get-LabRoot $InstallRoot
$ps = (Get-Command powershell.exe).Source
$tasks = @(
    @{ Name = 'CFP6789-Health'; Script = 'health.ps1'; Trigger = (New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddHours((Get-Date).Hour + 1) -RepetitionInterval (New-TimeSpan -Hours 1)) },
    @{ Name = 'CFP6789-Backup'; Script = 'backup.ps1'; Trigger = (New-ScheduledTaskTrigger -Daily -At '23:30') }
)
foreach ($t in $tasks) {
    $arg = "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $PSScriptRoot $t.Script)`" -InstallRoot `"$root`""
    if ($Remove) {
        if ($Apply) { Unregister-ScheduledTask -TaskName $t.Name -Confirm:$false -ErrorAction SilentlyContinue; Write-LabLog $root 'TASK_REMOVED' @{ task = $t.Name } }
        else { Write-Host "Sẽ gỡ: $($t.Name)" }
        continue
    }
    if ($Apply) {
        $action = New-ScheduledTaskAction -Execute $ps -Argument $arg
        Register-ScheduledTask -TaskName $t.Name -Action $action -Trigger $t.Trigger -Description 'CFP+ 6789 SANDBOX' -Force | Out-Null
        Write-LabLog $root 'TASK_REGISTERED' @{ task = $t.Name }
    } else {
        Write-Host "Sẽ đăng ký: $($t.Name) → $ps $arg"
    }
}
if (-not $Apply) { Write-Host 'Chưa thay đổi gì. Chạy lại với -Apply để đăng ký.' }
