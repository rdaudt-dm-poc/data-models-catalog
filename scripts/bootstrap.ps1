# Set up this models repository for working with the assistant: check out the app at
# the commit app.pin names, create .venv, and install the app's skills.
# Run it again whenever app.pin changes.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$pin = @{}
Get-Content app.pin | Where-Object { $_ -match '^\s*[a-z]+\s*:' } | ForEach-Object {
    $key, $value = $_ -split ':', 2
    $pin[$key.Trim()] = $value.Trim()
}
if ($pin.repo -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$') { throw "app.pin: repo must be owner/name" }
if ($pin.sha -notmatch '^[0-9a-f]{40}$') { throw "app.pin: sha must be a full commit id" }

function Run { & $args[0] $args[1..($args.Length - 1)]; if ($LASTEXITCODE) { throw "failed: $args" } }

if (-not (Test-Path .app/.git)) { Run git clone --quiet "https://github.com/$($pin.repo).git" .app }
Run git -C .app fetch --quiet origin
Run git -C .app checkout --quiet --detach $pin.sha

if (-not (Test-Path .venv)) { Run python -m venv .venv }
$py = Join-Path (Get-Location) ".venv/Scripts/python.exe"
if (-not (Test-Path $py)) { $py = Join-Path (Get-Location) ".venv/bin/python" }
Run $py -m pip install --quiet -r .app/requirements.txt
# The duplicate-table search. PyTorch first, from the CPU index, or pip may pull the GPU build.
if (Test-Path .app/requirements-similar.txt) {
    Run $py -m pip install --quiet torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu
    Run $py -m pip install --quiet -r .app/requirements-similar.txt
}

# Lets `python -m tools...` find the app from this directory.
$purelib = & $py -c "import sysconfig; print(sysconfig.get_paths()['purelib'])"
Set-Content -Path (Join-Path $purelib "dmc_app.pth") -Value (Resolve-Path .app).Path -Encoding ascii

New-Item -ItemType Directory -Force .claude/skills | Out-Null
Copy-Item -Recurse -Force ".app/authoring/skills/*" .claude/skills/
Write-Host "Ready: the app at $($pin.sha.Substring(0, 12)), skills installed in .claude/skills."
