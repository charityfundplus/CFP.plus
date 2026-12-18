# CFP+ • MỘT luật nhận diện tiến trình dùng chung • 6776 • v0.4.2 • SANDBOX
# Dùng chung cho: giao-lenovo\kiem-db-dang-chay.ps1 (bước 1 đối chiếu DB), discover-config.ps1 (bước 3 tạo cấu hình),
# backup-temporal-db.ps1 (bước 4 sao lưu) và supervisor.ps1 (Observe/Enforce). Chỉ đọc; không dừng, không khởi động gì.
# Luật:
#   1. Tiến trình khớp mẫu 'match' trên dòng lệnh.
#   2. Chỉ tính tiến trình GỐC: cha của nó không khớp cùng mẫu (venv python.exe sinh một python.exe con: tính là 1).
#   3. Mẫu Temporal neo ở ĐẦU dòng lệnh: chính chương trình là temporal hoặc temporal.exe (có hoặc không có đường dẫn, có hoặc
#      không có dấu ngoặc kép), rồi "server start-dev". Vỏ lệnh cmd/powershell có chữ "temporal.exe server start-dev" không tính.
#   4. Đạt khi có ĐÚNG 1 tiến trình gốc và PID đó bằng PID mong đợi (so theo số nguyên).
# Mọi hàm trả về hashtable chứa mảng, không trả mảng trần: Windows PowerShell 5.1 trải mảng 1 phần tử thành một đối tượng đơn,
# và ở 5.1 đối tượng đơn (CimInstance, pscustomobject) KHÔNG có .Count. Đó là lý do bước 3 ngày 18/12/2026 14:07 báo
# "mẫu khớp  tiến trình gốc" (trống số) và CHƯA ĐẠT cho cả Temporal 13168 lẫn Worker 43948, trong khi Supervisor (giữ mảng
# trong hashtable) vẫn đếm đúng 1 và báo GREEN.
$CfpTemporalMatch = '^\s*(?:"(?:[^"]*[\\/])?temporal(?:\.exe)?"|(?:[^\s"]*[\\/])?temporal(?:\.exe)?)\s+server\s+start-dev'
$CfpPythonPrefix = '^\s*(?:"(?:[^"]*[\\/])?python[\w.]*?(?:\.exe)?"|(?:[^\s"]*[\\/])?python[\w.]*?(?:\.exe)?)\s+'
$CfpRuleVersion = "cfp-process-rule/1"
function Find-CfpRoots($table, [string]$pattern) {
    $all = @($table | Where-Object { $_.CommandLine -and $_.CommandLine -match $pattern })
    $ids = @{}; foreach ($p in $all) { $ids[[int]$p.ProcessId] = $true }
    $roots = @($all | Where-Object { -not $ids.ContainsKey([int]$_.ParentProcessId) })
    return @{ all = $all; roots = $roots; pids = @($roots | ForEach-Object { [int]$_.ProcessId }) }
}
function Test-CfpRule($table, [string]$name, [string]$pattern, [int]$expectPid) {
    $f = Find-CfpRoots $table $pattern
    $n = @($f.roots).Count
    $ok = [bool]($n -eq 1 -and [int]@($f.roots)[0].ProcessId -eq $expectPid)
    return [ordered]@{ name = $name; ok = $ok; rule = $CfpRuleVersion; roots = $n; root_pids = @($f.pids); matched_all = @($f.all).Count; expect_pid = $expectPid; match = $pattern }
}
