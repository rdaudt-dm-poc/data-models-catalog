#!/usr/bin/env bash
# Set up this models repository for working with the assistant: check out the app at
# the commit app.pin names, create .venv, and install the app's skills.
# Run it again whenever app.pin changes.
set -euo pipefail
cd "$(dirname "$0")/.."

# tr: a Windows checkout may give app.pin CRLF line endings.
repo=$(tr -d '\r' < app.pin | sed -n 's/^repo: *//p')
sha=$(tr -d '\r' < app.pin | sed -n 's/^sha: *//p')
printf '%s' "$repo" | grep -Eq '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$' || { echo "app.pin: repo must be owner/name" >&2; exit 1; }
printf '%s' "$sha" | grep -Eq '^[0-9a-f]{40}$' || { echo "app.pin: sha must be a full commit id" >&2; exit 1; }

[ -d .app/.git ] || git clone --quiet "https://github.com/$repo.git" .app
git -C .app fetch --quiet origin
git -C .app checkout --quiet --detach "$sha"

[ -d .venv ] || python3 -m venv .venv 2>/dev/null || python -m venv .venv
if [ -x .venv/Scripts/python ]; then py=.venv/Scripts/python; else py=.venv/bin/python; fi
"$py" -m pip install --quiet -r .app/requirements.txt
# The duplicate-table search. PyTorch first, from the CPU index, or pip may pull the GPU build.
if [ -f .app/requirements-similar.txt ]; then
  "$py" -m pip install --quiet torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu
  "$py" -m pip install --quiet -r .app/requirements-similar.txt
fi

# Lets `python -m tools...` find the app from this directory.
purelib=$("$py" -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
printf '%s\n' "$(cd .app && pwd)" > "$purelib/dmc_app.pth"

mkdir -p .claude/skills
cp -R .app/authoring/skills/. .claude/skills/
echo "Ready: the app at ${sha:0:12}, skills installed in .claude/skills."
