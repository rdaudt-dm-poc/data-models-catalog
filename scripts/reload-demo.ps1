# Put models/ back to the demo baseline: the AdventureWorks models as extracted, in the
# current format. Everything else in the repository stays as it is.
#
#   scripts\reload-demo.ps1 [-Tag TAG] [-Pr]
#
#   (default)  a new branch demo/reload-<date> from where you are, with models/ restored and
#              committed. Nothing leaves your computer. For exploring.
#   -Pr        a new branch from origin/main, pushed, with a pull request that a data
#              architect merges (/decision self-merge). For resetting the shared demo.
#   -Tag TAG   the baseline to restore. Default: the newest demo-baseline-* tag.
#
# Refuses, and changes nothing, when there are uncommitted changes, or files of yours under
# models/ that are not committed. Same behaviour as reload-demo.sh.
param([string]$Tag = "", [switch]$Pr)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

function Fail($message) { [Console]::Error.WriteLine("reload-demo: $message"); exit 1 }
function Invoke-Git { & git @args; if ($LASTEXITCODE -ne 0) { Fail "git $($args -join ' ') failed" } }

$isRepo = (Test-Path models -PathType Container) -and (Test-Path app.pin) -and ((& git rev-parse --git-dir 2>$null) -ne $null)
if (-not $isRepo) { Fail "run this in the models repository (a git clone that has models/ and app.pin)" }

if (& git status --porcelain --untracked-files=no) { Fail "there are uncommitted changes; commit or stash them first. Nothing was changed." }
$mine = @(& git ls-files --others --exclude-standard models)
if ($mine.Count -gt 0) { Fail "these files under models/ are not committed and would be lost: $($mine -join ' ')" }

& git fetch --tags --quiet origin 2>$null
if (-not $Tag) {
    $Tag = (& git tag --list 'demo-baseline-*' --sort=-creatordate | Select-Object -First 1)
    if (-not $Tag) { Fail "no baseline tag (demo-baseline-*) found, even after fetching tags. Ask a data architect to publish one." }
}
& git rev-parse --verify --quiet "$Tag^{commit}" *> $null
if ($LASTEXITCODE -ne 0) { Fail "tag $Tag does not exist" }
$short = (& git rev-parse --short "$Tag^{commit}")

& git diff --quiet $Tag -- models
$same = ($LASTEXITCODE -eq 0)
$inTag = @(& git ls-tree -r --name-only $Tag models)
$extra = @(& git ls-files models | Where-Object { $inTag -notcontains $_ })
if ($same -and $extra.Count -eq 0) { Write-Output "models/ is already at $Tag ($short). Nothing to do."; exit 0 }

$base = "demo/reload-$(Get-Date -Format yyyy-MM-dd)"
$branch = $base; $n = 2
while ((& git branch --list $branch)) { $branch = "$base-$n"; $n++ }

if ($Pr) {
    & git fetch --quiet origin main
    if ($LASTEXITCODE -ne 0) { Fail "cannot fetch origin/main" }
    Invoke-Git switch -c $branch origin/main --quiet
} else {
    Invoke-Git switch -c $branch --quiet
}
Invoke-Git rm -r -q --ignore-unmatch models
Invoke-Git checkout -q $Tag -- models
Invoke-Git add models
Invoke-Git commit -q -m "Reload the demo baseline $Tag"
Write-Output "models/ restored from $Tag ($short) on branch $branch."

if ($Pr) {
    Invoke-Git push -u origin $branch
    & gh pr create --base main --title "Reload the demo baseline ($Tag)" --body "Justification: restores models/ to the demo baseline $Tag. A data architect merges this with /decision self-merge."
}
