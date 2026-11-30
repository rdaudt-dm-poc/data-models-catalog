"""Who is downstream of a change.

Usage: python -m tools.impact BASE_SHA HEAD_SHA [--out FILE]

Lineage comes from the checkout (main in CI). Column use is followed through
the ETL column mappings and, for views, by finding the column name in the SQL.
"""

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from tools.check_parse import load_change
from tools.diff_classify import BREAKING, Change, classify
from tools.erd import mermaid
from tools.lineage import FileLineage
from tools.validate import model_errors

LINEAGE = Path(__file__).parent.parent / "lineage" / "lineage.json"
MARKER = "<!-- impact-report -->"


@dataclass
class Hit:
    name: str
    kind: str        # view | table | consumer
    uses: bool       # False: downstream of the object, not known to use the column
    synthetic: bool
    strict: bool = False


@dataclass
class Impact:
    change: Change
    rating: str      # breaking | review | unknown | safe
    hits: list[Hit]


def _view_uses(sql: str, column: str) -> bool:
    named = re.search(rf"(?<![A-Za-z0-9_]){re.escape(column)}(?![A-Za-z0-9_])", sql, re.I)
    everything = re.search(r"\bselect\s+(\w+\.)?\*", sql, re.I)
    return bool(named or everything)


def _walk(change: Change, objects: dict[str, dict], lineage) -> list[Hit]:
    hits: dict[str, Hit] = {}
    queue = [(change.fqn, change.column, False)]
    visited = set()

    def add(hit):
        known = hits.get(hit.name)
        if known is None or (hit.uses and not known.uses):
            hits[hit.name] = hit

    while queue:
        node, column, synthetic = queue.pop(0)
        if (node, column) in visited:
            continue
        visited.add((node, column))
        for consumer in lineage.consumers(node):
            add(Hit(consumer["name"], "consumer", True, True,
                    consumer.get("tolerance") == "strict" and consumer.get("select_star", False)))
        for edge in lineage.downstream(node):
            target = objects.get(edge["to"], {})
            kind = target.get("kind", "table")
            uses, next_column = True, column
            if column is not None and "columns" in edge:
                mapped = [t for s, t in edge["columns"] if s.lower() == column.lower()]
                uses, next_column = bool(mapped), (mapped[0] if mapped else column)
            elif column is not None and kind == "view":
                uses = _view_uses(target["sql"], column)
            through = synthetic or bool(edge["synthetic"])
            add(Hit(edge["to"], kind, uses, through))
            if uses:
                queue.append((edge["to"], next_column, through))
    return sorted(hits.values(), key=lambda h: (not h.uses, h.kind == "consumer", h.name))


def assess(changes: list[Change], base: dict[str, dict], lineage) -> list[Impact]:
    """base maps file path to model: what is downstream today."""
    objects = {f"{m['physical']['database']}.{m['physical']['schema']}.{m['physical']['name']}": m
               for m in base.values()}
    impacts = []
    for change in changes:
        if change.kind not in BREAKING:
            rating = "review" if change.kind == "added" and change.required else "safe"
            impacts.append(Impact(change, rating, []))
            continue
        hits = _walk(change, objects, lineage)
        if any(h.uses and h.strict for h in hits):
            rating = "breaking"
        elif any(h.uses for h in hits):
            rating = "review"
        else:
            rating = "unknown"
        impacts.append(Impact(change, rating, hits))
    return impacts


def justified(body: str | None) -> bool:
    text = re.sub(r"<!--.*?-->", "", body or "", flags=re.S)
    return re.search(r"(?im)^\s*justification:[ \t]*\S", text) is not None


def unjustified(impacts: list[Impact], body: str | None) -> list[Impact]:
    """Breaking changes with something known to use them, in a PR that gives no reason."""
    if justified(body):
        return []
    return [i for i in impacts if i.change.kind in BREAKING and any(h.uses for h in i.hits)]


def _safe(text: str) -> str:
    """Names come from the PR: strip what could form markup, then show as code."""
    return "`" + re.sub(r"[`|<>\r\n]", "", text) + "`"


_MEANING = {
    "breaking": "**breaking**: a consumer that reads every column depends on this",
    "review": "**needs review**: something downstream uses this",
    "unknown": "**unknown**: no lineage shows what uses this, which does not prove nothing does",
    "safe": "safe",
}


def render(impacts: list[Impact], lineage, diagram: str) -> str:
    lines = [MARKER, "## Impact report", ""]
    if not impacts:
        lines.append("No model changes.")
    for impact in impacts:
        change = impact.change
        subject = change.fqn + (f".{change.column}" if change.column else "")
        detail = f" ({_safe(change.detail)})" if change.detail else ""
        lines.append(f"### {change.kind.replace('_', ' ')}: {_safe(subject)}{detail}")
        lines.append(_MEANING[impact.rating])
        if change.warning:
            lines.append(f"Warning: {_safe(change.warning)}")
        using = [h for h in impact.hits if h.uses]
        others = [h for h in impact.hits if not h.uses]
        for hit in using[:30]:
            mark = " (synthetic)" if hit.synthetic else ""
            strict = ", reads every column" if hit.strict else ""
            lines.append(f"- {hit.kind} {_safe(hit.name)}{strict}{mark}")
        if len(using) > 30:
            lines.append(f"- and {len(using) - 30} more")
        if others:
            names = ", ".join(_safe(h.name) for h in others[:15])
            lines.append(f"- downstream of the object, not known to use this column: {names}")
        lines.append("")
    cover = lineage.coverage()
    lines.append(
        f"Lineage coverage: {cover['edges']} edges, {cover['synthetic']} synthetic, generated "
        f"{cover['generated_at']}. Consumers are synthetic. Column use in views is judged by name."
    )
    if diagram:
        lines += ["", "### Changed objects", "", "```mermaid", diagram.rstrip(), "```"]
    return "\n".join(lines)[:60000] + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("head")
    parser.add_argument("--out")
    args = parser.parse_args()

    base_texts, head_texts = load_change(args.base, args.head)
    if model_errors(head_texts):
        text = f"{MARKER}\n## Impact report\n\nNot built: fix the model-schema check first.\n"
    else:
        load = lambda files: {path: yaml.safe_load(t) for path, t in files.items()}
        base, head = load(base_texts), load(head_texts)
        lineage = FileLineage.from_file(LINEAGE)
        changes = classify(base, head)
        text = render(assess(changes, base, lineage), lineage, mermaid(changes, base, head))
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    print(text.encode("ascii", "backslashreplace").decode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
