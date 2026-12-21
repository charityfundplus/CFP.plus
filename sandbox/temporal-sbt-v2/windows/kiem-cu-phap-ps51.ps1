# Kiểm cú pháp mọi tệp .ps1 theo cách Windows PowerShell 5.1 đọc tệp: có BOM UTF-8 thì đọc UTF-8, không có BOM thì đọc
# theo trang mã ANSI (Windows-1252). Tệp có ký tự ngoài ASCII mà thiếu BOM là LỖI (5.1 sẽ hiểu sai tiếng Việt).
# Dùng: pwsh -File windows/kiem-cu-phap-ps51.ps1 (hoặc powershell.exe -File ... trên Windows). Mã thoát 0 = đạt.
param([string]$Thu = $PSScriptRoot)
$loi = 0; $n = 0
foreach ($f in Get-ChildItem -Recurse -File $Thu -Include *.ps1, *.psm1, *.psd1) {
    $n++
    $b = [IO.File]::ReadAllBytes($f.FullName)
    $bom = ($b.Length -ge 3 -and $b[0] -eq 0xEF -and $b[1] -eq 0xBB -and $b[2] -eq 0xBF)
    $t = if ($bom) { [Text.Encoding]::UTF8.GetString($b, 3, $b.Length - 3) } else { [Text.Encoding]::GetEncoding(1252).GetString($b) }
    $tok = $null; $err = $null
    [void][System.Management.Automation.Language.Parser]::ParseInput($t, [ref]$tok, [ref]$err)
    $na = [bool]($t -match '[^\x00-\x7F]')
    $ok = ($err.Count -eq 0) -and ($bom -or -not $na)
    Write-Host ("{0} {1}: BOM={2} ngoai_ASCII={3} loi_cu_phap={4}" -f $(if ($ok) { "DAT:" } else { "TRUOT:" }), $f.Name, $bom, $na, $err.Count)
    foreach ($e in $err) { Write-Host ("   dong {0}: {1}" -f $e.Extent.StartLineNumber, $e.Message) }
    if (-not $ok) { $loi++ }
}
if ($loi -or -not $n) { Write-Host "KET QUA: TRUOT $loi/$n"; exit 1 } else { Write-Host "KET QUA: DAT $n/$n"; exit 0 }
