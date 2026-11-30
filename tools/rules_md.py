"""Generate standards/RULES.md from standards/rules.yaml.

Usage: python -m tools.rules_md
"""

from pathlib import Path

import yaml

STANDARDS = Path(__file__).parent.parent / "standards"


def render(rules: list[dict]) -> str:
    lines = [
        "# Data modeling standards (DM-STD-01 v1.0)",
        "",
        "Generated from `rules.yaml` by `python -m tools.rules_md`. Do not edit by hand.",
        "",
        "Checks report only violations that a pull request introduces.",
        "",
        "| ID | Rule | Severity | Checked by |",
        "|---|---|---|---|",
    ]
    checked = {"deterministic": "validator", "ai": "AI reviewer", "both": "validator and AI reviewer"}
    for rule in rules:
        by = "not enforced yet" if "not_enforced" in rule else checked[rule["enforcement"]]
        statement = rule["statement"].replace("<", "&lt;").replace("|", "\\|")
        lines.append(f"| {rule['id']} | {statement} | {rule['severity']} | {by} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    rules = yaml.safe_load((STANDARDS / "rules.yaml").read_text(encoding="utf-8"))
    (STANDARDS / "RULES.md").write_text(render(rules), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
