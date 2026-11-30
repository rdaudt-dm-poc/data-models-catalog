"""Which origin and change-class labels a pull request should carry.

Usage: python -m tools.routing BASE_SHA HEAD_SHA --author LOGIN

Prints {"add": [...], "remove": [...], "reviewers": [...]}. config/people.yaml comes from the
checkout (main in CI).
"""

import argparse
import json
from pathlib import Path

import yaml

from tools.check_parse import load_change
from tools.diff_classify import BREAKING, classify
from tools.validate import model_errors

PEOPLE = Path(__file__).parent.parent / "config" / "people.yaml"
MANAGED = ["origin:project", "origin:da", "change:breaking", "change:additive", "change:other"]
_ADDITIVE = {"added", "object_added"}


def labels(author: str, people: dict[str, str], changes: list, changed: bool):
    roles = {login.lower(): role for login, role in people.items()}
    role = roles.get(author.lower())
    add = [f"origin:{role}"] if role else []
    if changed:
        kinds = {c.kind for c in changes}
        classes = []
        if kinds & BREAKING:
            classes.append("change:breaking")
        if kinds & _ADDITIVE:
            classes.append("change:additive")
        add += classes or ["change:other"]
    return add, [label for label in MANAGED if label not in add]


def reviewers(author: str, people: dict[str, str]) -> list[str]:
    """Who to ask for help. Logins, because the App cannot request a team."""
    return [login for login, role in people.items()
            if role == "da" and login.lower() != author.lower()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("head")
    parser.add_argument("--author", required=True)
    args = parser.parse_args()

    base_texts, head_texts = load_change(args.base, args.head)
    changes = []
    if not model_errors(head_texts):
        load = lambda files: {path: yaml.safe_load(text) for path, text in files.items()}
        changes = classify(load(base_texts), load(head_texts))
    people = yaml.safe_load(PEOPLE.read_text(encoding="utf-8"))
    add, remove = labels(args.author, people, changes, base_texts != head_texts)
    print(json.dumps({"add": add, "remove": remove,
                      "reviewers": reviewers(args.author, people)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
