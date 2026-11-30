"""Integrity checks for model files. File content is data: never executed.

Usage: python -m tools.validate HEAD_SHA

All model files at HEAD_SHA are checked, not only changed ones, so that a
deleted or renamed object cannot leave a reference behind.
"""

import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from tools.check_parse import model_files, parse_errors

SCHEMA = Path(__file__).parent.parent / "schema" / "model.schema.json"


def model_errors(files: dict[str, str]) -> list[str]:
    """Map of path -> content for every file under models/; one message per problem."""
    validator = Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
    errors = [f"{path}: only .yaml files belong under models/"
              for path in files if not path.endswith(".yaml")]
    ids: dict[str, str] = {}
    references: list[tuple[str, str]] = []

    for path, content in files.items():
        if not path.endswith(".yaml"):
            continue
        unparsed = parse_errors({path: content})
        if unparsed:
            errors += unparsed
            continue
        model = yaml.safe_load(content)
        invalid = [f"{path}: {error.json_path}: {error.message[:300]}"
                   for error in validator.iter_errors(model)]
        errors += invalid
        if not isinstance(model, dict):
            continue

        declared = [model.get("id")]
        if not invalid:
            relationships = model.get("relationships", [])
            declared += [item["id"] for item in model["attributes"] + relationships]
            references += [(path, r["to"]) for r in relationships]
            references += [(path, target) for target in model.get("depends_on", [])]
        for identifier in declared:
            if not isinstance(identifier, str):
                continue
            if identifier in ids:
                errors.append(f"{path}: id {identifier} is already used in {ids[identifier]}")
            ids.setdefault(identifier, path)

    errors += [f"{path}: refers to {target}, which no model defines"
               for path, target in references if target not in ids]
    return errors


def main() -> int:
    files = model_files(sys.argv[1])
    errors = model_errors(files)
    print(f"Checked {len(files)} model file(s), {len(errors)} problem(s).")
    for error in errors:
        print(ascii(error))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
