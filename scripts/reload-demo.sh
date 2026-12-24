#!/usr/bin/env bash
# Put models/ back to the demo baseline: the AdventureWorks models as extracted, in the
# current format. Everything else in the repository stays as it is.
#
#   scripts/reload-demo.sh [--tag TAG] [--local | --pr]
#
#   --local (default)  a new branch demo/reload-<date> from where you are, with models/ restored
#                      and committed. Nothing leaves your computer. For exploring.
#   --pr               a new branch from origin/main, pushed, with a pull request that
#                      a data architect merges (/decision self-merge). For resetting the shared demo.
#   --tag TAG          the baseline to restore. Default: the newest demo-baseline-* tag.
#
# Refuses, and changes nothing, when there are uncommitted changes, or files of yours under
# models/ that are not committed. The baseline is made by the extraction, see docs/releasing.md
# in the app repository.
set -euo pipefail
cd "$(dirname "$0")/.."

mode=local
tag=
while [ $# -gt 0 ]; do
  case "$1" in
    --local) mode=local ;;
    --pr) mode=pr ;;
    --tag) shift; tag=${1:-}; [ -n "$tag" ] || { echo "reload-demo: --tag needs a name" >&2; exit 1; } ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "reload-demo: unknown option $1" >&2; exit 1 ;;
  esac
  shift
done

fail() { echo "reload-demo: $*" >&2; exit 1; }

[ -d models ] && [ -f app.pin ] && git rev-parse --git-dir >/dev/null 2>&1 \
  || fail "run this in the models repository (a git clone that has models/ and app.pin)"

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  fail "there are uncommitted changes; commit or stash them first. Nothing was changed."
fi
mine=$(git ls-files --others --exclude-standard models)
[ -z "$mine" ] || fail "these files under models/ are not committed and would be lost: $(echo "$mine" | tr '\n' ' ')"

git fetch --tags --quiet origin 2>/dev/null || true
if [ -z "$tag" ]; then
  tag=$(git tag --list 'demo-baseline-*' --sort=-creatordate | head -n 1)
  [ -n "$tag" ] || fail "no baseline tag (demo-baseline-*) found, even after fetching tags. Ask a data architect to publish one."
fi
git rev-parse --verify --quiet "$tag^{commit}" >/dev/null || fail "tag $tag does not exist"

if git diff --quiet "$tag" -- models && [ -z "$(git ls-tree -r --name-only "$tag" models | sort | comm -13 - <(git ls-files models | sort))" ]; then
  echo "models/ is already at $tag ($(git rev-parse --short "$tag^{commit}")). Nothing to do."
  exit 0
fi

branch="demo/reload-$(date +%Y-%m-%d)"
n=2; base=$branch
while git show-ref --verify --quiet "refs/heads/$branch"; do branch="$base-$n"; n=$((n + 1)); done

if [ "$mode" = pr ]; then
  git fetch --quiet origin main || fail "cannot fetch origin/main"
  git switch -c "$branch" origin/main --quiet
else
  git switch -c "$branch" --quiet
fi
git rm -r -q --ignore-unmatch models
git checkout "$tag" -- models
git add models
git commit -q -m "Reload the demo baseline $tag"
echo "models/ restored from $tag ($(git rev-parse --short "$tag^{commit}")) on branch $branch."

if [ "$mode" = pr ]; then
  git push -u origin "$branch"
  gh pr create --base main --title "Reload the demo baseline ($tag)" \
    --body "Justification: restores models/ to the demo baseline $tag. A data architect merges this with /decision self-merge."
fi
