# CFP+ 6789 Quant & Compute Lab • tiện ích dùng chung cho máy SBT Windows
# SANDBOX PRACTICE GO • PRODUCTION NO GO • không xoá dữ liệu • không chi phí • không giao dịch thật
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-LabRoot {
    param([string]$InstallRoot)
    if (-not $InstallRoot) { $InstallRoot = Join-Path $env:LOCALAPPDATA 'CFP\6789-quant-lab' }
    foreach ($d in 'releases', 'evidence', 'logs', 'backups', 'restore') {
        New-Item -ItemType Directory -Force -Path (Join-Path $InstallRoot $d) | Out-Null
    }
    return $InstallRoot
}

function Get-Stamp { (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ') }

function Write-LabLog {
    param([string]$Root, [string]$Event, [hashtable]$Data = @{})
    $rec = [ordered]@{ utc = (Get-Date).ToUniversalTime().ToString('o'); host = $env:COMPUTERNAME; event = $Event }
    foreach ($k in $Data.Keys) { $rec[$k] = $Data[$k] }
    $line = ($rec | ConvertTo-Json -Compress -Depth 6)
    Add-Content -Path (Join-Path $Root ("logs\lab-" + (Get-Date).ToString('yyyyMMdd') + '.jsonl')) -Value $line -Encoding utf8
    Write-Host "[$Event] $line"
}

function Find-Python {
    # Ưu tiên Python launcher của Windows; yêu cầu 3.11+
    foreach ($cand in @(@('py', '-3'), @('python'))) {
        $exe = $cand[0]
        if (Get-Command $exe -ErrorAction SilentlyContinue) {
            $args2 = @($cand | Select-Object -Skip 1) + @('-c', 'import sys;print(sys.version_info[:2]>=(3,11))')
            $ok = & $exe @args2 2>$null
            if ($ok -eq 'True') { return , $cand }
        }
    }
    throw 'Không tìm thấy Python 3.11+ (cài từ python.org hoặc Microsoft Store, miễn phí).'
}

function Get-CurrentRelease {
    param([string]$Root)
    $p = Join-Path $Root 'current.txt'
    if (Test-Path $p) { return (Get-Content $p -Raw).Trim() }
    return $null
}

function Set-CurrentRelease {
    param([string]$Root, [string]$Release)
    $cur = Get-CurrentRelease $Root
    if ($cur) { Set-Content -Path (Join-Path $Root 'previous.txt') -Value $cur -Encoding utf8 }
    Set-Content -Path (Join-Path $Root 'current.txt') -Value $Release -Encoding utf8
}

function Get-ReleasePython {
    param([string]$Root, [string]$Release)
    $py = Join-Path $Root "releases\$Release\venv\Scripts\python.exe"
    if (-not (Test-Path $py)) { throw "Không có môi trường Python cho bản $Release" }
    return $py
}

function Invoke-LabTests {
    # Chạy toàn bộ pytest + tạo Evidence cho một bản phát hành. Trả về $true nếu PASS.
    param([string]$Root, [string]$Release)
    $py = Get-ReleasePython $Root $Release
    $src = Join-Path $Root "releases\$Release\src"
    $out = Join-Path $Root ("evidence\" + $Release + '-' + (Get-Stamp))
    New-Item -ItemType Directory -Force -Path $out | Out-Null
    Push-Location $src
    try {
        & $py -m pytest -q -p no:cacheprovider "--junitxml=$out\pytest_junit.xml" *> "$out\pytest.log"
        $testCode = $LASTEXITCODE
        & $py scripts\make_evidence.py *> "$out\make_evidence.log"
        $evCode = $LASTEXITCODE
        if (Test-Path 'evidence\model_runs.json') { Copy-Item 'evidence\model_runs.json' $out }
        & $py -c "import platform,sys;print(platform.platform(), sys.version)" *> "$out\environment.txt"
    } finally { Pop-Location }
    Get-ChildItem $out -File | Get-FileHash -Algorithm SHA256 |
        ForEach-Object { "{0}  {1}" -f $_.Hash.ToLower(), (Split-Path $_.Path -Leaf) } |
        Set-Content -Path "$out\SHA256SUMS.txt" -Encoding utf8
    $pass = ($testCode -eq 0 -and $evCode -eq 0)
    Write-LabLog $Root 'TESTS' @{ release = $Release; pytest_exit = $testCode; evidence_exit = $evCode; pass = $pass; evidence_dir = $out }
    return $pass
}
