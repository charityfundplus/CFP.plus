# Giám sát: chạy nhanh 15 module (seed 42) và kiểm tra API nếu đang chạy. Ghi một dòng JSON vào logs\.
# Dùng cho báo cáo theo giờ (đăng ký bằng register-tasks.ps1).
param([string]$InstallRoot, [int]$ApiPort = 8000)
. (Join-Path $PSScriptRoot 'common.ps1')
$root = Get-LabRoot $InstallRoot
$rel = Get-CurrentRelease $root
if (-not $rel) { Write-LabLog $root 'HEALTH' @{ ok = $false; reason = 'chưa cài' }; exit 2 }
$py = Get-ReleasePython $root $rel
$src = Join-Path $root "releases\$rel\src"
$code = @'
import json, time
from cfpq.gateway_adapter import ALL_MODELS
out = {}
for k, m in ALL_MODELS.items():
    t = time.perf_counter()
    try:
        r = m.run({"n_sims": 20000} if k == "mc_es" else ({"paths": 50} if k == "avellaneda_stoikov" else {}), 42)
        out[k] = {"pass": r["all_checks_pass"], "s": round(time.perf_counter() - t, 2), "out_sha": r["output_sha256"][:16]}
    except Exception as e:
        out[k] = {"pass": False, "error": repr(e)[:200]}
print(json.dumps(out))
'@
Push-Location $src
try { $json = $code | & $py - 2>&1 | Select-Object -Last 1 } finally { Pop-Location }
$models = $null
try { $models = $json | ConvertFrom-Json } catch { }
$failed = @()
if ($models) { $failed = @($models.PSObject.Properties | Where-Object { -not $_.Value.pass } | ForEach-Object { $_.Name }) }
$api = 'NOT_RUNNING'
try {
    $h = Invoke-RestMethod -Uri "http://127.0.0.1:$ApiPort/health" -TimeoutSec 5
    $api = if ($h.ok -and -not $h.live_trading) { 'OK' } else { 'UNEXPECTED' }
} catch { }
# Báo cáo tự vận hành theo giờ (UTC+7) — ghi thêm vào logs\hourly-YYYYMMDD.txt
Push-Location $src
try { $hourly = & $py scripts\hourly_report.py 2>&1 | Out-String; $hourlyCode = $LASTEXITCODE } finally { Pop-Location }
Add-Content -Path (Join-Path $root ("logs\hourly-" + (Get-Date).ToString('yyyyMMdd') + '.txt')) -Value $hourly -Encoding utf8
$ok = ($null -ne $models) -and ($failed.Count -eq 0) -and ($api -ne 'UNEXPECTED') -and ($hourlyCode -eq 0)
Write-LabLog $root 'HEALTH' @{ ok = $ok; release = $rel; failed = $failed; api = $api; disk_free_gb = [math]::Round((Get-PSDrive -Name ($root.Substring(0, 1))).Free / 1GB, 1) }
if (-not $ok) { exit 1 }
