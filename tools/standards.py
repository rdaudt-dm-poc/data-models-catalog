"""Run the deterministic rules and report what a change introduces.

Usage: python -m tools.standards BASE_SHA HEAD_SHA [--report FILE]

Only violations that are not already present where the branch left BASE_SHA are
reported. Rules and exceptions come from the checkout (main in CI).
"""

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

import yaml

from tools.check_parse import model_files
from tools.checks import CHECKS
from tools.validate import model_errors

STANDARDS = Path(__file__).parent.parent / "standards"


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    element: str
    path: str
    message: str


def findings(models: dict[str, dict], rules: list[dict]) -> list[Finding]:
    index = {model["id"]: model for model in models.values()}
    return [
        Finding(rule["id"], rule["severity"], element, path, message)
        for rule in rules if rule["id"] in CHECKS and "not_enforced" not in rule
        for path, model in sorted(models.items())
        for element, message in CHECKS[rule["id"]](model, index, rule)
    ]


def new_findings(base, head, rules, exceptions) -> list[Finding]:
    """Findings present at head and not at base, minus standing exceptions."""
    existing = {(f.rule, f.element, f.message) for f in findings(base, rules)}
    return [
        f for f in findings(head, rules)
        if (f.rule, f.element, f.message) not in existing
        and not any(e["rule"] == f.rule and fnmatchcase(f.element, e["element"]) for e in exceptions)
    ]


def _line(text: str, element: str) -> int:
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip().removeprefix("- ") == f"id: {element}":
            return number
    return 1


def report(found: list[Finding], texts: dict[str, str]) -> dict:
    """The body of a check run: conclusion, summary and line annotations."""
    blocking = sum(f.severity == "blocking" for f in found)
    rows = [f"- **{f.rule}** ({f.severity}) `{f.element}`: {f.message}" for f in found]
    summary = "\n".join(rows) or "This change introduces no violation of the deterministic rules."
    return {
        "name": "standards",
        "status": "completed",
        "conclusion": "failure" if blocking else "success",
        "output": {
            "title": f"{blocking} blocking, {len(found) - blocking} advisory",
            "summary": summary[:60000],
            "annotations": [{
                "path": f.path,
                "start_line": (line := _line(texts.get(f.path, ""), f.element)),
                "end_line": line,
                "annotation_level": "failure" if f.severity == "blocking" else "warning",
                "title": f.rule,
                "message": f.message,
            } for f in found[:50]],  # the API accepts 50 per request
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("head")
    parser.add_argument("--report")
    args = parser.parse_args()

    fork_point = subprocess.run(
        ["git", "merge-base", args.base, args.head], capture_output=True, check=True, text=True
    ).stdout.strip()
    head_texts = model_files(args.head)

    if model_errors(head_texts):
        payload = {
            "name": "standards", "status": "completed", "conclusion": "failure",
            "output": {"title": "Model files are not valid",
                       "summary": "The rules were not run. Fix the model-schema check first."},
        }
    else:
        load = lambda files: {path: yaml.safe_load(text) for path, text in files.items()}
        rules = yaml.safe_load((STANDARDS / "rules.yaml").read_text(encoding="utf-8"))
        exceptions = yaml.safe_load((STANDARDS / "exceptions.yaml").read_text(encoding="utf-8")) or []
        found = new_findings(load(model_files(fork_point)), load(head_texts), rules, exceptions)
        payload = report(found, head_texts)

    payload["head_sha"] = args.head
    if args.report:
        Path(args.report).write_text(json.dumps(payload), encoding="utf-8")
    print(ascii(payload["output"]["title"]))
    for row in payload["output"]["summary"].splitlines():
        print(ascii(row))
    return 0 if payload["conclusion"] == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
