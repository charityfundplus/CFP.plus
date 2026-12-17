# Nâng cấp an toàn: lấy đúng commit trên nhánh sandbox, cài thành bản mới, chỉ chuyển sang khi kiểm thử PASS.
# Bản cũ giữ nguyên để khôi phục. Không merge, không đẩy, chỉ đọc từ GitHub.
param(
    [Parameter(Mandatory = $true)][string]$RepoDir,                 # bản clone CFP.plus trên máy SBT
    [Parameter(Mandatory = $true)][string]$Commit,                  # SHA đầy đủ 40 ký tự do 87783/Human Governance chỉ định
    [string]$Branch = 'sandbox/6789-quant-lab-p0',
    [string]$InstallRoot
)
. (Join-Path $PSScriptRoot 'common.ps1')
$root = Get-LabRoot $InstallRoot
if ($Commit -notmatch '^[0-9a-f]{40}$') { throw 'Commit phải là SHA đầy đủ 40 ký tự (không nâng cấp theo tên nhánh trôi nổi).' }

& git -C $RepoDir fetch --depth 50 origin $Branch
if ($LASTEXITCODE -ne 0) { throw 'git fetch thất bại' }
& git -C $RepoDir cat-file -e "$Commit^{commit}"
if ($LASTEXITCODE -ne 0) { throw "Không tìm thấy commit $Commit trên nhánh $Branch" }

$stage = Join-Path $root ("restore\upgrade-" + $Commit.Substring(0, 12) + '-' + (Get-Stamp))
& git -C $RepoDir worktree add --detach $stage $Commit
if ($LASTEXITCODE -ne 0) { throw 'git worktree add thất bại' }

$before = Get-CurrentRelease $root
& (Join-Path $PSScriptRoot 'install.ps1') -SourceDir (Join-Path $stage 'sandbox\6789-quant-lab') -InstallRoot $root -Release $Commit.Substring(0, 12)
if ($LASTEXITCODE -ne 0) {
    Write-LabLog $root 'UPGRADE_REJECTED' @{ commit = $Commit; kept = $before }
    exit 1
}
Write-LabLog $root 'UPGRADE_DONE' @{ commit = $Commit; previous = $before; current = (Get-CurrentRelease $root) }
