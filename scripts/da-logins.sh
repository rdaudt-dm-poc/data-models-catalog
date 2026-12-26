#!/usr/bin/env bash
# Print the GitHub logins (lower case, one per line) that have the role `da` in the
# `people:` section of config/project.yaml (or the file named as the first argument).
# Used by the notify workflows so the data architect list is stated in one place only.
set -euo pipefail
tr -d '\r' < "${1:-config/project.yaml}" | awk '
  /^people:/ { in_people = 1; next }
  in_people && /^[^ #]/ { in_people = 0 }
  in_people && /^[ ]+[^ #][^:]*:[ ]*da[ ]*(#.*)?$/ {
    login = $0
    sub(/^[ ]+/, "", login); sub(/:.*/, "", login); gsub(/["\047]/, "", login)
    print tolower(login)
  }'
