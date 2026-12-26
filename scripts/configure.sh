#!/usr/bin/env bash
# Write or check this deployment's settings: config/project.yaml, .github/CODEOWNERS and the
# repo line of app.pin. Everything after the script name goes to the app's configure tool:
#   scripts/configure.sh                       ask the questions and write the files
#   scripts/configure.sh --answers FILE        no questions
#   scripts/configure.sh --check               report what is missing (reads GitHub with gh)
set -euo pipefail
cd "$(dirname "$0")/.."

[ -d .app/.git ] || bash scripts/bootstrap.sh
if [ -x .venv/Scripts/python ]; then py=.venv/Scripts/python; else py=.venv/bin/python; fi
exec "$py" -m tools.configure "$@"
