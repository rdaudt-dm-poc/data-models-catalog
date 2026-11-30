"""Run the deterministic rules and report what a change introduces.

Usage: python -m tools.standards BASE_SHA HEAD_SHA [--report FILE] [--pr-body FILE]

Only violations that are not already present where the branch left BASE_SHA are
reported. I-01 also needs the PR description and lineage. Rules, exceptions and
lineage come from the checkout (main in CI).
"""

import argparse
import json
import sys
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

import yaml

from tools.check_parse import load_change
from tools.checks import CHECKS
from tools.diff_classify import classify
from tools.impact import LINEAGE, assess, unjustified
from tools.lineage import FileLineage
from tools.validate import model_errors

STANDARDS = Path(__file__).parent.parent / "standards"
# Rules about the change itself rather than the resulting models.
CHANGE_RULES = {"I-01"}
_PAST = {"object_dropped": "dropped", "object_renamed": "renamed", "dropped": "dropped",
         "renamed": "renamed", "type_narrowed": "narrowed", "nullability_tightened": "made not null",
         "key_changed": "given a different key"}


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


def _excepted(finding: Finding, exceptions) -> bool:
    return any(e["rule"] == finding.rule and fnmatchcase(finding.element, e["element"])
               for e in exceptions)


def change_findings(base, head, rules, exceptions, lineage, body) -> list[Finding]:
    """I-01: a breaking change with downstream use needs a reason in the PR."""
    rule = next(r for r in rules if r["id"] == "I-01")
    impacts = assess(classify(base, head), base, lineage)
    found = [
        Finding(rule["id"], rule["severity"], i.change.element, i.change.path,
                f"{i.change.column or i.change.fqn} was {_PAST[i.change.kind]} and is used downstream; "
                "add a line starting 'Justification:' to the PR description")
        for i in unjustified(impacts, body)
    ]
    return [f for f in found if not _excepted(f, exceptions)]


def new_findings(base, head, rules, exceptions) -> list[Finding]:
    """Findings present at head and not at base, minus standing exceptions."""
    existing = {(f.rule, f.element, f.message) for f in findings(base, rules)}
    return [
        f for f in findings(head, rules)
        if (f.rule, f.element, f.message) not in existing
        and not _excepted(f, exceptions)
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
            } for f in [f for f in found if f.path in texts][:50]],  # 50 per request
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("head")
    parser.add_argument("--report")
    parser.add_argument("--pr-body")
    args = parser.parse_args()

    base_texts, head_texts = load_change(args.base, args.head)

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
        base, head = load(base_texts), load(head_texts)
        body = Path(args.pr_body).read_text(encoding="utf-8") if args.pr_body else ""
        found = new_findings(base, head, rules, exceptions)
        found += change_findings(base, head, rules, exceptions, FileLineage.from_file(LINEAGE), body)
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
