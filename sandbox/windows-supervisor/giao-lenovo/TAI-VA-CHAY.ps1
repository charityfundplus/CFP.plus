# CFP+ • Tải gói Supervisor v0.4.2.1 theo đúng một commit rồi chạy CHAY-GIAO-VIEC.ps1
# 6776 • SANDBOX. Chỉ đọc kho công khai charityfundplus/cfp.plus tại commit được ghim; kiểm SHA256 từng tệp trước khi chạy.
# KHÔNG: dừng Worker hay Temporal, khởi động lại Windows, đăng ký Task Scheduler, chuyển Enforce, đẩy gì lên mạng.
# Dùng: powershell -NoProfile -ExecutionPolicy Bypass -File TAI-VA-CHAY.ps1 -Commit <SHA 40 ký tự> -ExpectSelfSha256 <SHA256 tệp này>
param(
    [Parameter(Mandatory = $true)][string]$Commit,
    [string]$Dest = "",
    [string]$Root = "C:\Users\ai69\AppData\Local\CFP-HUB69",
    [string]$BaseUrl = "",   # chỉ để dùng bản sao khác; SHA256 vẫn bắt buộc khớp
    [string]$ExpectSelfSha256 = "",   # SHA256 của chính tệp này, lấy từ tin giao việc; lệch thì dừng
    [switch]$DungCauHinhMoi,  # giữ để tương thích lệnh cũ; từ v0.4.2.1 dùng mẫu mới là MẶC ĐỊNH
    [switch]$GiuCauHinhCu     # chuyển cho CHAY-GIAO-VIEC.ps1: giữ supervisor.json có sẵn nếu kiểm lại ĐẠT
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
    "BAN-VA-v0.4.md" = "f21fd22b58c732bc6470594a45f58adf7c8126751de93230d8f22cd495bb999c"
    "README.md" = "6749a61994d6b043609ab5854cd79eb500803b64255dcf54d086afb9a69dd008"
    "backup-temporal-db.ps1" = "8d6652c720069c0e209408c6b432ae825c0db3c03f8306aa769c5ea6d4b1bc6c"
    "cfp_sqlite_backup.py" = "4411b85e247556eb1b97d4499ae60af750ddfbbc88ee25f365b168ae0cd49c4f"
    "diagnose.ps1" = "cb181a60d1de305ca3d60888cd842e3404dffcd37db5ee6cb65a4e450b19fd58"
    "discover-config.ps1" = "a8cae0d037e4b2fd249195d814ac2d741564147ea9b7e10b4972887e8b1f2455"
    "export-status.ps1" = "87a4aff6efbb0f9a2b1518a923a2e349e56774304c79c1198b7dbbcf40b0b543"
    "register-supervisor.ps1" = "fcb2d6225ff3493e91e41407b4f247df01f05b89c89840109a227112b5ca6c00"
    "supervisor.example.json" = "2dccf2f7e6a8a053481df876ad7117513fbcb36a8ff040ef0aacd22b2d4d144a"
    "supervisor.ps1" = "bb111c6f461425f8d5d6b4fb2bd83a3deaad00ae0075c377ea15e168a107b863"
    "test-recovery.ps1" = "b5d9d8dee98a23e41fee9b51735aaba3369e51d6a176173bc2d0008678222ea9"
    "nhan-dien-tien-trinh.ps1" = "c8c028379022d0336e03f6b9be6e1748a8bf18e10d7c2efdc33c18fa63abc6da"
    "giao-lenovo/kiem-db-dang-chay.ps1" = "d3166b7c516c25cbe63d7a43713419b35eefe3d81a1cf2c2b44b87bfe30781ea"
    "giao-lenovo/CHAY-GIAO-VIEC.ps1" = "cf3618c5e71ef2e16473026bf640074034a8ed2237cdfe0c7bd5ae84c7de3824"
    "giao-lenovo/GIAO-VIEC.md" = "2fd21ecb619e01bd3690622f8ccdcf96a65bd35e7a24af7139111024e897c34c"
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
& (Join-Path (Join-Path $pkg "giao-lenovo") "CHAY-GIAO-VIEC.ps1") -Root $Root -Commit $Commit -GiuCauHinhCu:$GiuCauHinhCu
exit $LASTEXITCODE
