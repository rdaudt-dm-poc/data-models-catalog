"""The AI review around the model call: what goes in, and what is published.

Usage:
  python -m tools.review prepare BASE_SHA HEAD_SHA --body FILE --out DIR
  python -m tools.review extract STREAM_FILE --out FILE
  python -m tools.review finish BASE_SHA HEAD_SHA [--raw FILE] [--previous FILE] [--body FILE] --out DIR

The model has no tools: everything it reads is in the prompt, and every line
that comes from the pull request is numbered so it cannot pass as instructions.
Its output is only data. Severity and the verdict are decided here, from the
rule catalog in the checkout (main in CI).
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml

from tools.check_parse import load_change
from tools.diff_classify import classify
from tools.impact import LINEAGE, assess, render
from tools.lineage import FileLineage
from tools.standards import STANDARDS, _line, change_findings, new_findings
from tools.validate import model_errors

SKILL = Path(__file__).parent.parent / ".claude" / "skills" / "model-review" / "SKILL.md"
MARKER = "<!-- ai-review"
LIMIT = 200_000  # characters of changed model text sent to the model

_STRING = {"type": "string"}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["findings", "observations"],
    "properties": {
        "findings": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["rule", "file", "line", "message", "suggestion"],
            "properties": {"rule": _STRING, "file": _STRING, "line": {"type": "integer"},
                           "message": _STRING, "suggestion": _STRING}}},
        "observations": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["message"], "properties": {"message": _STRING}}},
    },
}


class ReviewError(Exception):
    """There is no verdict. The check fails."""


def _numbered(text: str) -> str:
    return "\n".join(f"{n}| {line}" for n, line in enumerate(text.splitlines(), 1)) or "(empty)"


def build_prompt(rules: str, exceptions: str, changed: dict[str, tuple[str, str]], changes: str,
                 impact: str, validator: str, body: str) -> str:
    """changed maps path to (text before, text after)."""
    sections = [("RULE CATALOG", rules), ("STANDING EXCEPTIONS", exceptions or "(none)")]
    sections += [
        ("PULL REQUEST DESCRIPTION", _numbered(body)),
        ("DIFF CLASSIFICATION", _numbered(changes)),
        ("IMPACT REPORT", _numbered(impact)),
        ("VALIDATOR FINDINGS", _numbered(validator)),
    ]
    for path, (before, after) in sorted(changed.items()):
        name = json.dumps(path)
        sections.append((f"FILE {name} BEFORE", _numbered(before)))
        sections.append((f"FILE {name} AFTER", _numbered(after)))
    return "\n\n".join(f"=== {title} ===\n{text}" for title, text in sections) + "\n"


def system_prompt(skill: str) -> str:
    return re.sub(r"\A---\n.*?\n---\n\s*", "", skill, flags=re.S)


def read_stream(text: str) -> dict:
    """The structured output of a `claude -p --output-format stream-json` run."""
    messages = []
    for line in text.splitlines():
        try:
            messages.append(json.loads(line))
        except ValueError:
            continue
    messages = [m for m in messages if isinstance(m, dict)]
    init = next((m for m in messages if m.get("type") == "system" and m.get("subtype") == "init"), None)
    if init is None:
        raise ReviewError("the run did not start")
    extra = [t for t in init.get("tools", ["unknown"]) if t != "StructuredOutput"]
    if extra or init.get("mcp_servers"):
        raise ReviewError(f"the run had tools it must not have: {extra or init['mcp_servers']}")
    result = next((m for m in reversed(messages) if m.get("type") == "result"), {})
    if result.get("subtype") != "success" or result.get("is_error"):
        raise ReviewError(f"the run did not finish: {result.get('subtype', 'no result')}")
    if not isinstance(result.get("structured_output"), dict):
        raise ReviewError("the run returned no structured output")
    return result["structured_output"]


def _items(raw, key: str) -> list[dict]:
    items = raw.get(key) if isinstance(raw, dict) else None
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise ReviewError(f"the output has no list of {key}")
    return items


def normalize(raw, rules: list[dict], paths: set[str], rules_sha: str, validator=()) -> dict:
    """The model's output as the published contract, plus what the validator found."""
    catalog = {r["id"]: r for r in rules
               if r["enforcement"] in ("ai", "both") and "not_enforced" not in r}
    findings, observations = [], [{"message": str(o.get("message", ""))}
                                  for o in _items(raw, "observations")]
    for item in _items(raw, "findings"):
        rule = catalog.get(str(item.get("rule", "")))
        message = str(item.get("message", ""))
        if rule is None:
            label = f"{item.get('rule')}: " if item.get("rule") else ""
            observations.append({"message": label + message})
            continue
        line = item.get("line")
        findings.append({
            "id": f"F{len(findings) + 1}",
            "rule": rule["id"],
            "file": item.get("file") if item.get("file") in paths else "",
            "line": line if isinstance(line, int) and line > 0 else 1,
            "severity": rule["severity"],
            "message": message,
            "suggestion": str(item.get("suggestion", "")),
        })
    seen = {(f["rule"], f["file"]) for f in findings}
    for item in validator:
        if (item["rule"], item["file"]) not in seen:
            findings.append({"id": f"F{len(findings) + 1}", "suggestion": "", **item})
    blocked = any(f["severity"] == "blocking" for f in findings)
    return {"verdict": "not_recommended" if blocked else "recommended", "rules_sha": rules_sha,
            "findings": findings, "observations": observations}


def _safe(text: str) -> str:
    """Model text can echo the pull request: no markup, mentions or links."""
    text = " ".join(text.split()).replace("<", "").replace(">", "")
    text = text.replace("@", "@​").replace("://", ":​//").replace("www.", "www​.")
    text = text.replace("](", "] (")
    if len(text) <= 3000:
        return text
    return text[:3000].rsplit(" ", 1)[0] + " …"


def _summary(result: dict | None, reason: str, heading: str = "No verdict.") -> str:
    if result is None:
        return f"**{heading}** {reason}"
    verdict = "Recommended" if result["verdict"] == "recommended" else "Not recommended"
    lines = [f"**{verdict}.** This is advice: a data architect decides."]
    for f in result["findings"]:
        where = f" `{f['file']}` line {f['line']}" if f["file"] else ""
        lines.append(f"\n**{f['id']} · {f['rule']} · {f['severity']}**{where}\n")
        lines.append(f"{_safe(f['message'])}")
        if f["suggestion"]:
            lines.append(f"\nSuggestion: {_safe(f['suggestion'])}")
    if result["observations"]:
        lines.append("\n**Observations** (never block)\n")
        lines += [f"- {_safe(o['message'])}" for o in result["observations"][:20]]
    return "\n".join(lines)


def _data(result: dict | None, head_sha: str, runs: int) -> str:
    """For tools.decisions. IDs and hashes only, on the second line, where no
    text from the model or the pull request can be."""
    data = {"verdict": result["verdict"] if result else None,
            "rules_sha": result["rules_sha"] if result else None, "head": head_sha, "runs": runs,
            "findings": [{key: f[key] for key in ("id", "rule", "severity")}
                         for f in (result["findings"] if result else [])]}
    return f"<!-- ai-data {json.dumps(data)} -->"


def comment(result: dict | None, failures: int, head_sha: str, reason: str = "",
            heading: str = "No verdict.", runs: int = 0) -> str:
    foot = f"Reviewed commit {head_sha[:8]}."
    if result:
        foot += f" Rules {result['rules_sha']}."
    return (f"{MARKER} failures={failures} -->\n{_data(result, head_sha, runs)}\n## AI review\n\n"
            f"{_summary(result, reason, heading)[:50000]}\n\n{foot}\n")


def failed_count(previous: str) -> int:
    found = re.match(r"<!-- ai-review failures=(\d+) -->", previous or "")
    return int(found.group(1)) if found else 0


def run_count(previous: str) -> int:
    """How many reviews have reached a verdict, from the comment being replaced."""
    found = re.match(r"<!-- ai-review failures=\d+ -->\r?\n<!-- ai-data (\{.*\}) -->", previous or "")
    return json.loads(found[1])["runs"] if found else 0


def routing(result: dict | None, previous: int) -> dict:
    passed = bool(result) and result["verdict"] == "recommended"
    return {"passed": passed, "failures": 0 if passed else previous + 1}


def _payload(conclusion: str, title: str, summary: str, head_sha: str) -> dict:
    return {"name": "ai-review", "head_sha": head_sha, "status": "completed",
            "conclusion": conclusion, "output": {"title": title, "summary": summary[:60000]}}


def check(result: dict | None, head_sha: str, texts: dict[str, str], reason: str = "") -> dict:
    """The body of the ai-review check run. No verdict is a failure."""
    passed = bool(result) and result["verdict"] == "recommended"
    findings = result["findings"] if result else []
    blocking = sum(f["severity"] == "blocking" for f in findings)
    title = (f"{blocking} blocking, {len(findings) - blocking} advisory" if result else "No verdict")
    payload = _payload("success" if passed else "failure", title, _summary(result, reason), head_sha)
    annotations = []
    for f in [f for f in findings if f["file"] in texts][:50]:
        line = min(f["line"], len(texts[f["file"]].splitlines()) or 1)
        annotations.append({
            "path": f["file"], "start_line": line, "end_line": line,
            "annotation_level": "failure" if f["severity"] == "blocking" else "warning",
            "title": f["rule"], "message": f["message"][:600] or f["rule"]})
    payload["output"]["annotations"] = annotations
    return payload


def precheck(base: dict[str, str], head: dict[str, str]) -> str:
    """unchanged | invalid | too_large | review"""
    changed = [p for p in base.keys() | head.keys() if base.get(p) != head.get(p)]
    if not changed:
        return "unchanged"
    if model_errors(head):
        return "invalid"
    if sum(len(base.get(p, "")) + len(head.get(p, "")) for p in changed) > LIMIT:
        return "too_large"
    return "review"


_SKIPPED = {
    "unchanged": "This pull request changes no model file, so there was nothing to review.",
    "invalid": "Not reviewed: fix the model-schema check first.",
    "too_large": "The change is too large for the AI review. A data architect has to review it.",
}


def _read(name: str) -> str:
    return (STANDARDS / name).read_text(encoding="utf-8")


def _rules_sha() -> str:
    text = _read("rules.yaml") + _read("exceptions.yaml")
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def _models(texts: dict[str, str]) -> dict:
    return {path: yaml.safe_load(text) for path, text in texts.items()}


def validator_findings(base_texts: dict[str, str], head_texts: dict[str, str], body: str):
    """What the standards check reports for this change."""
    base, head = _models(base_texts), _models(head_texts)
    rules = yaml.safe_load(_read("rules.yaml"))
    exceptions = yaml.safe_load(_read("exceptions.yaml")) or []
    found = new_findings(base, head, rules, exceptions)
    return found + change_findings(base, head, rules, exceptions,
                                   FileLineage.from_file(LINEAGE), body)


def prompt_for(base_texts: dict[str, str], head_texts: dict[str, str], body: str) -> str:
    base, head = _models(base_texts), _models(head_texts)
    lineage = FileLineage.from_file(LINEAGE)
    changes = classify(base, head)
    found = validator_findings(base_texts, head_texts, body)
    changed = {p: (base_texts.get(p, ""), head_texts.get(p, ""))
               for p in base_texts.keys() | head_texts.keys()
               if base_texts.get(p) != head_texts.get(p)}
    return build_prompt(
        _read("rules.yaml"), _read("exceptions.yaml"), changed,
        "\n".join(f"{c.kind} {c.fqn} {c.column or ''} {c.detail}".rstrip() for c in changes)
        or "(no structural change)",
        render(assess(changes, base, lineage), lineage, ""),
        "\n".join(f"{f.rule} {f.element}: {f.message}" for f in found) or "(none)",
        body)


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", errors="replace", newline="\n")


def _optional(path: str | None) -> str:
    return Path(path).read_text(encoding="utf-8") if path and Path(path).is_file() else ""


def main() -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "finish"):
        command = commands.add_parser(name)
        command.add_argument("base")
        command.add_argument("head")
        command.add_argument("--out", required=True)
        command.add_argument("--body")
    commands.choices["finish"].add_argument("--raw")
    commands.choices["finish"].add_argument("--previous")
    extract = commands.add_parser("extract")
    extract.add_argument("stream")
    extract.add_argument("--out", required=True)
    args = parser.parse_args()

    if args.command == "extract":
        try:
            raw = read_stream(_optional(args.stream))
        except ReviewError as error:
            print(ascii(str(error)))
            return 1
        _write(Path(args.out), json.dumps(raw))
        return 0

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    base_texts, head_texts = load_change(args.base, args.head)
    status = precheck(base_texts, head_texts)

    if args.command == "prepare":
        _write(out / "status.txt", status)
        if status == "review":
            _write(out / "system.txt", system_prompt(SKILL.read_text(encoding="utf-8")))
            _write(out / "prompt.txt", prompt_for(base_texts, head_texts, _optional(args.body)))
            _write(out / "schema.json", json.dumps(SCHEMA))
        print(status)
        return 0

    previous = failed_count(_optional(args.previous))
    runs = run_count(_optional(args.previous))
    result, reason = None, _SKIPPED.get(status, "")
    if status == "review":
        try:
            text = _optional(args.raw)
            if not text:
                raise ReviewError("the model call returned nothing. See the Actions log")
            validator = [{"rule": f.rule, "severity": f.severity, "message": f.message,
                          "file": f.path, "line": _line(head_texts.get(f.path, ""), f.element)}
                         for f in validator_findings(base_texts, head_texts, _optional(args.body))]
            result = normalize(json.loads(text), yaml.safe_load(_read("rules.yaml")),
                               set(base_texts) | set(head_texts), _rules_sha(), validator)
        except (ReviewError, ValueError) as error:
            reason = f"The review did not complete: {_safe(str(error))}."

    payload = check(result, args.head, head_texts, reason)
    route = routing(result, previous)
    if status == "unchanged":
        # Nothing was judged: the check passes, but this is not a recommendation.
        payload = _payload("success", "No model changes", reason, args.head)
        route = {"passed": False, "failures": 0}
    elif status == "invalid":
        route = {"passed": False, "failures": previous}
    _write(out / "check.json", json.dumps(payload))
    heading = "Nothing to review." if status == "unchanged" else "No verdict."
    _write(out / "comment.md", comment(result, route["failures"], args.head, reason, heading,
                                      runs + bool(result)))
    _write(out / "routing.json", json.dumps(route))
    if result:
        _write(out / "result.json", json.dumps(result, indent=2))
    print(ascii(payload["output"]["title"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
