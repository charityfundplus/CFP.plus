# CFP+ 6776 • Chạy bộ giám sát (Observe) bằng cấu hình lenovo-giam-sat.json do bộ cài ghi. Không bí mật, không sửa gì.
$ErrorActionPreference = "Stop"
$c = Get-Content (Join-Path $PSScriptRoot "lenovo-giam-sat.json") -Raw | ConvertFrom-Json
$env:CFP_LENOVO_STATE_DIR = $c.CFP_LENOVO_STATE_DIR
$env:CFP_BACKEND_PATH = $c.CFP_BACKEND_PATH
$env:CFP_GIAM_SAT_DIR = $c.CFP_GIAM_SAT_DIR
& $c.PYTHON (Join-Path $PSScriptRoot "..\giam_sat.py") --chu-ky 10
