"""What the decision log says about the AI review, by origin of the change.

Usage: python -m tools.metrics [--file FILE] [--since PR]

Without --file the log is read from origin/decision-log (run `git fetch` first).
--since leaves out earlier pull requests, such as test runs.
"""

import argparse
import json
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path

ORIGINS = ("project", "da")


def _hours(entry: dict) -> float:
    end = entry["merged_at"] or entry["closed_at"]
    when = lambda text: datetime.fromisoformat(text.replace("Z", "+00:00"))
    return (when(end) - when(entry["opened_at"])).total_seconds() / 3600


def _agreed(entry: dict):
    """True or False when the DA's action says something about the verdict, else None."""
    merged = entry["merge"] is not None
    if entry["ai_verdict"] == "not_recommended":
        return not merged
    if entry["ai_verdict"] == "recommended":
        if entry["rejected"]:
            return False
        return True if merged else None
    return None


def _mean(values: list):
    return round(sum(values) / len(values), 1) if values else None


def compute(entries: list[dict], since: int = 0) -> dict:
    last = {e["pr"]: e for e in entries}  # a reopened pull request is logged again
    chosen = [e for e in last.values() if e["models"] and e["pr"] >= since]
    result = {}
    for origin in ORIGINS:
        mine = [e for e in chosen if e["origin"] == origin]
        judged = [a for a in map(_agreed, mine) if a is not None]
        result[origin] = {
            "pull_requests": len(mine),
            "merged": sum(e["merge"] is not None for e in mine),
            "bypass": sum(e["merge"] == "bypass" for e in mine),
            "self_merge": sum(e["decision"] == "self-merge" for e in mine),
            "unexplained_bypass": sum(e["merge"] == "bypass" and not e["decision"] for e in mine),
            "agreement": (sum(judged), len(judged)),
            "rejected_findings": dict(Counter(f["rule"] for e in mine for f in e["findings"]
                                              if f["disposition"] == "reject")
                                      + Counter(m["rule"] for e in mine for m in e["misread"])),
            "missed": dict(Counter(m["rule"] for e in mine for m in e["missed"])),
            "ai_runs": _mean([e["ai_runs"] for e in mine if e["ai_runs"]]),
            "hours": _mean([_hours(e) for e in mine]),
        }
    return result


def _per_rule(counts: dict) -> str:
    return ", ".join(f"{rule} x{n}" for rule, n in sorted(counts.items())) or "none"


def render(result: dict) -> str:
    lines = []
    for origin, m in result.items():
        lines.append(f"== origin: {origin}")
        if not m["pull_requests"]:
            lines.append("No model pull requests logged.\n")
            continue
        agreed, judged = m["agreement"]
        lines += [
            f"Model pull requests:          {m['pull_requests']} ({m['merged']} merged)",
            f"AI verdict vs DA decision:    {agreed} of {judged} agree",
            f"Findings DAs rejected:        {_per_rule(m['rejected_findings'])}",
            f"Findings the AI missed:       {_per_rule(m['missed'])}",
            f"Bypass merges:                {m['bypass']} of {m['merged']} "
            f"({m['self_merge']} self-merges, {m['unexplained_bypass']} without a decision)",
            f"AI runs per pull request:     {m['ai_runs'] if m['ai_runs'] is not None else 'no data'}",
            f"Hours from open to decision:  {m['hours']}",
            "",
        ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file")
    parser.add_argument("--since", type=int, default=0)
    args = parser.parse_args()
    if args.file:
        text = Path(args.file).read_text(encoding="utf-8")
    else:
        text = subprocess.run(["git", "show", "origin/decision-log:decisions.jsonl"],
                              capture_output=True, check=True, encoding="utf-8").stdout
    entries = [json.loads(line) for line in text.splitlines() if line.strip()]
    print(render(compute(entries, args.since)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
