#!/usr/bin/env bash
# Print `true` or `false`: whether the integration named as the first argument is switched on in
# the `integrations:` section of config/project.yaml (or the file named as the second argument):
#
#   integrations:
#     telegram:
#       enabled: true
#
# Off is the default: a missing file, section or integration, or any other value, prints `false`.
# Write the section in block style with true or false; the script does not read flow style.
# Used by the `gate` job of every workflow that talks to an outside service.
set -euo pipefail
name="${1:?usage: integration-enabled.sh <integration> [project.yaml]}"
file="${2:-config/project.yaml}"
if [ ! -f "$file" ]; then
  echo false
  exit 0
fi
tr -d '\r' < "$file" | awk -v name="$name" '
  /^integrations:/ { in_section = 1; next }
  in_section && /^[^ #]/ { in_section = 0; in_entry = 0 }
  in_section && /^  [^ #]/ {
    key = $0; sub(/^  /, "", key); sub(/:.*/, "", key); gsub(/["\047]/, "", key)
    in_entry = (key == name)
    next
  }
  in_section && in_entry && /^    enabled:[ ]*(true|True|TRUE)[ ]*(#.*)?$/ { found = 1 }
  END { print found ? "true" : "false" }'
