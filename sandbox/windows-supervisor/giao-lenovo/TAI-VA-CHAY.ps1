# CFP+ • Tải gói Supervisor v0.4 theo đúng một commit rồi chạy CHAY-GIAO-VIEC.ps1
# 6776 • SANDBOX. Chỉ đọc kho công khai charityfundplus/cfp.plus tại commit được ghim; kiểm SHA256 từng tệp trước khi chạy.
# KHÔNG: dừng Worker hay Temporal, khởi động lại Windows, đăng ký Task Scheduler, chuyển Enforce, đẩy gì lên mạng.
# Dùng: powershell -NoProfile -ExecutionPolicy Bypass -File TAI-VA-CHAY.ps1 -Commit <SHA 40 ký tự> -ExpectSelfSha256 <SHA256 tệp này>
param(
    [Parameter(Mandatory = $true)][string]$Commit,
    [string]$Dest = "",
    [string]$Root = "C:\Users\ai69\AppData\Local\CFP-HUB69",
    [string]$BaseUrl = "",   # chỉ để dùng bản sao khác; SHA256 vẫn bắt buộc khớp
    [string]$ExpectSelfSha256 = ""   # SHA256 của chính tệp này, lấy từ tin giao việc; lệch thì dừng
)
$ErrorActionPreference = "Stop"
if ($Commit -notmatch '^[0-9a-f]{40}$') { throw "Commit phải là SHA đầy đủ 40 ký tự thường (không dùng tên nhánh, để mọi lần chạy dùng cùng một mã)." }
if ($ExpectSelfSha256) {
    $self = (Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($self -ne $ExpectSelfSha256.ToLowerInvariant()) { Write-Host "DỪNG: TAI-VA-CHAY.ps1 có SHA256 $self, tin giao việc ghi $ExpectSelfSha256. Không chạy gì."; exit 3 }
    Write-Host "  [ĐÚNG SHA256] TAI-VA-CHAY.ps1"
}
if (-not $Dest) { $Dest = Join-Path $Root ("goi-supervisor-" + $Commit.Substring(0, 7)) }
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch {}
$base = if ($BaseUrl) { $BaseUrl.TrimEnd("/") } else { "https://raw.githubusercontent.com/charityfundplus/cfp.plus/$Commit/sandbox/windows-supervisor" }
# Đường dẫn tương đối → SHA256 mong đợi (sinh lúc đóng gói; tệp nào lệch là dừng)
$Files = [ordered]@{
    "BAN-VA-v0.4.md" = "557f6cf0f26aa2247a76286f80850993a0738bd50f9046fa8aaa7083e63cec3f"
    "README.md" = "6749a61994d6b043609ab5854cd79eb500803b64255dcf54d086afb9a69dd008"
    "backup-temporal-db.ps1" = "491b7863e88acc7c9e1956a55bea1444fb204268e4def3bd508de9170e40731f"
    "cfp_sqlite_backup.py" = "4411b85e247556eb1b97d4499ae60af750ddfbbc88ee25f365b168ae0cd49c4f"
    "diagnose.ps1" = "cb181a60d1de305ca3d60888cd842e3404dffcd37db5ee6cb65a4e450b19fd58"
    "discover-config.ps1" = "ad1cb9f60e3a1eaac8f2bc5bd3aec06439995e19606939a25225b8b62b3da274"
    "export-status.ps1" = "87a4aff6efbb0f9a2b1518a923a2e349e56774304c79c1198b7dbbcf40b0b543"
    "register-supervisor.ps1" = "fcb2d6225ff3493e91e41407b4f247df01f05b89c89840109a227112b5ca6c00"
    "supervisor.example.json" = "32b3e5c92fabf08e08335e150413e7e70117939012b9b8edbcf9b577cf0cc685"
    "supervisor.ps1" = "9ba289a6d3a2780f70c84a52c419e860bfd83be861b41b5ce4502fca7faf4590"
    "test-recovery.ps1" = "b5d9d8dee98a23e41fee9b51735aaba3369e51d6a176173bc2d0008678222ea9"
    "giao-lenovo/kiem-db-dang-chay.ps1" = "1db401700225c2dafac6af72d4ab1b1b57cde154a860124daf630a5548e44294"
    "giao-lenovo/CHAY-GIAO-VIEC.ps1" = "b7e7d922c398832015acded1c4919f6c21c70542fa6305545dd87f6697e71fd8"
    "giao-lenovo/GIAO-VIEC.md" = "13c232aa92dd88026403f4395d0a6a1715103fbd09447123d56b7f48549c93b6"
}
$wc = New-Object Net.WebClient
$bad = @()
foreach ($rel in $Files.Keys) {
    $out = Join-Path (Join-Path $Dest "windows-supervisor") $rel
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $out) | Out-Null
    $have = if (Test-Path -LiteralPath $out) { (Get-FileHash -LiteralPath $out -Algorithm SHA256).Hash.ToLowerInvariant() } else { "" }
    if ($have -ne $Files[$rel]) {
        $tmp = "$out.tai"
        $wc.DownloadFile("$base/$rel", $tmp)
        $got = (Get-FileHash -LiteralPath $tmp -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($got -ne $Files[$rel]) { $bad += "$rel (nhận $got, cần $($Files[$rel]))"; Remove-Item -LiteralPath $tmp -Force; continue }
        Move-Item -LiteralPath $tmp -Destination $out -Force
    }
    Write-Host "  [ĐÚNG SHA256] $rel"
}
if ($bad.Count) { Write-Host "DỪNG: tệp tải về không khớp SHA256, không chạy gì:"; $bad | ForEach-Object { Write-Host "  $_" }; exit 2 }
$pkg = Join-Path $Dest "windows-supervisor"
Write-Host "Gói ở: $pkg"
& (Join-Path (Join-Path $pkg "giao-lenovo") "CHAY-GIAO-VIEC.ps1") -Root $Root -Commit $Commit
exit $LASTEXITCODE
