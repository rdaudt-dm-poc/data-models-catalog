# Write or check this deployment's settings: config/project.yaml, .github/CODEOWNERS and the
# repo line of app.pin. Everything after the script name goes to the app's configure tool:
#   scripts/configure.ps1                      ask the questions and write the files
#   scripts/configure.ps1 --answers FILE       no questions
#   scripts/configure.ps1 --check              report what is missing (reads GitHub with gh)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path .app/.git)) { & "$PSScriptRoot/bootstrap.ps1"; if ($LASTEXITCODE) { throw "bootstrap failed" } }
$py = Join-Path (Get-Location) ".venv/Scripts/python.exe"
if (-not (Test-Path $py)) { $py = Join-Path (Get-Location) ".venv/bin/python" }
& $py -m tools.configure @args
exit $LASTEXITCODE
