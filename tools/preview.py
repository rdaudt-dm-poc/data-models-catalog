"""Check a drafted change before committing it.

Usage: python -m tools.preview [--base origin/main] [--body FILE]

Reads the models in the working tree and compares them with where the branch
left the base. Runs what CI runs, except the AI review: validation, the
deterministic rules, change classes and the impact report.
"""

import argparse
import subprocess
import sys
from pathlib import Path

import yaml

from tools.check_parse import model_files
from tools.diff_classify import classify
from tools.impact import LINEAGE, MARKER, assess, render
from tools.lineage import FileLineage
from tools.paths import models_root, pin_warning
from tools.review import validator_findings
from tools.routing import labels
from tools.validate import model_errors


def working_files(root: Path) -> dict[str, str]:
    """Every file under models/ as it is on disk, keyed like the git paths."""
    return {path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted((root / "models").rglob("*")) if path.is_file()}


def preview(base: dict[str, str], head: dict[str, str], body: str) -> tuple[str, bool]:
    """The report, and whether model-schema and standards would pass."""
    changed = sorted(p for p in base.keys() | head.keys() if base.get(p) != head.get(p))
    if not changed:
        return "No model file changed.\n", True
    lines = [f"Changed model files ({len(changed)}):"] + [f"- {path}" for path in changed]

    errors = model_errors(head)
    lines += ["", "## model-schema"]
    if errors:
        lines += [f"- {error}" for error in errors] + ["", "Fix these first."]
        return "\n".join(lines) + "\n", False
    lines.append("pass")

    found = validator_findings(base, head, body)
    lines += ["", "## standards"]
    lines += [f"- {f.rule} ({f.severity}) {f.path} {f.element}: {f.message}" for f in found] or ["pass"]

    load = lambda files: {path: yaml.safe_load(text) for path, text in files.items()}
    before, after = load(base), load(head)
    changes = classify(before, after)
    classes = [name for name in labels("", {}, changes, True)[0] if name.startswith("change:")]
    lineage = FileLineage.from_file(LINEAGE)
    report = render(assess(changes, before, lineage), lineage, "").replace(MARKER + "\n", "")
    lines += ["", "## change classes", ", ".join(classes), "", report.rstrip()]
    return "\n".join(lines) + "\n", not any(f.severity == "blocking" for f in found)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--body")
    args = parser.parse_args()

    root = models_root()
    warning = pin_warning(root)
    if warning:
        print(warning, file=sys.stderr)
    fork_point = subprocess.run(["git", "merge-base", args.base, "HEAD"], cwd=root,
                                capture_output=True, check=True, text=True).stdout.strip()
    body = Path(args.body).read_text(encoding="utf-8") if args.body else ""
    text, ok = preview(model_files(fork_point, root), working_files(root), body)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(text, end="")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
