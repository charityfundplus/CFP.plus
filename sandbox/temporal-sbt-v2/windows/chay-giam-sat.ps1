# CFP+ 6776 • Chạy bộ giám sát (Observe) bằng cấu hình lenovo-giam-sat.json do bộ cài ghi. Không bí mật, không sửa gì.
$ErrorActionPreference = "Stop"
$c = [IO.File]::ReadAllText((Join-Path $PSScriptRoot "lenovo-giam-sat.json"), [Text.Encoding]::UTF8) | ConvertFrom-Json
$env:CFP_LENOVO_STATE_DIR = $c.CFP_LENOVO_STATE_DIR
$env:CFP_BACKEND_PATH = $c.CFP_BACKEND_PATH
$env:CFP_GIAM_SAT_DIR = $c.CFP_GIAM_SAT_DIR
# 0023: các khóa CFP_*/TEMPORAL_* thêm trong cấu hình (CFP_HB_MAX_GIAY, CFP_BACKEND_LOCAL_URL, CFP_KIEM_TRUNG) cũng được đặt
foreach ($p in $c.PSObject.Properties) { if ($p.Name -match '^(CFP_|TEMPORAL_)[A-Z0-9_]+$') { [Environment]::SetEnvironmentVariable($p.Name, [string]$p.Value, 'Process') } }
$env:PYTHONIOENCODING = "utf-8"; $env:PYTHONUTF8 = "1"   # Windows: in tiếng Việt không lỗi mã hóa
& $c.PYTHON (Join-Path $PSScriptRoot "..\giam_sat.py") --chu-ky 10
