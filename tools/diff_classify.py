"""What changed between two sets of models, compared by stable ID."""

import re
from dataclasses import dataclass

# Changes that can break something downstream.
BREAKING = {"object_dropped", "object_renamed", "dropped", "renamed", "type_narrowed",
            "nullability_tightened", "key_changed"}

_INTEGERS = ["tinyint", "smallint", "int", "bigint"]


@dataclass
class Change:
    kind: str
    element: str            # stable id of the changed attribute or object
    object_id: str
    fqn: str                # Database.Schema.Name as lineage knows it (before the change)
    path: str
    column: str | None = None
    detail: str = ""
    required: bool = False  # an added column that cannot be null
    warning: str = ""


def _fqn(model) -> str:
    physical = model["physical"]
    return f"{physical['database']}.{physical['schema']}.{physical['name']}"


def _parse_type(text: str):
    name, _, arguments = text.lower().partition("(")
    values = [float("inf") if a.strip() == "max" else int(a)
              for a in re.findall(r"max|\d+", arguments)]
    return name.strip(), values


def _type_change(old: str, new: str) -> str:
    """Widening only when no value can be lost; anything unclear counts as narrowing."""
    (old_name, old_args), (new_name, new_args) = _parse_type(old), _parse_type(new)
    widened = False
    if old_name in _INTEGERS and new_name in _INTEGERS:
        widened = _INTEGERS.index(new_name) > _INTEGERS.index(old_name)
    elif old_name == new_name and old_name in ("decimal", "numeric") and len(old_args) == 2 == len(new_args):
        widened = new_args[1] >= old_args[1] and new_args[0] - new_args[1] >= old_args[0] - old_args[1]
    elif old_name == new_name and len(old_args) == 1 == len(new_args):
        widened = new_args[0] > old_args[0]
    return "type_widened" if widened else "type_narrowed"


def _keys(model):
    """Key definitions by attribute id, so that renaming a key column is not a key change."""
    ids = {a["physical"]["name"]: a["id"] for a in model["attributes"]}
    keys = model.get("keys", {"primary": [], "unique": []})
    as_ids = lambda names: tuple(ids.get(name, name) for name in names)
    return as_ids(keys["primary"]), sorted(as_ids(key) for key in keys["unique"])


def _attribute_changes(old, new, path):
    base = {"object_id": old["id"], "fqn": _fqn(old), "path": path}
    before = {a["id"]: a for a in old["attributes"]}
    after = {a["id"]: a for a in new["attributes"]}
    added_names = {a["physical"]["name"] for i, a in after.items() if i not in before}
    dropped_names = {a["physical"]["name"] for i, a in before.items() if i not in after}
    reused = added_names & dropped_names
    warning = lambda name: f"ID changed for column {name}: reported as a drop and an add" if name in reused else ""

    for identifier, a in before.items():
        name = a["physical"]["name"]
        if identifier not in after:
            yield Change("dropped", identifier, column=name, warning=warning(name), **base)
            continue
        was, now = a["physical"], after[identifier]["physical"]
        if was["name"] != now["name"]:
            yield Change("renamed", identifier, column=name, detail=f"now {now['name']}", **base)
        if was["type"].lower() != now["type"].lower():
            yield Change(_type_change(was["type"], now["type"]), identifier, column=name,
                         detail=f"{was['type']} to {now['type']}", **base)
        if was["nullable"] != now["nullable"]:
            kind = "nullability_loosened" if now["nullable"] else "nullability_tightened"
            yield Change(kind, identifier, column=name, **base)
    for identifier, a in after.items():
        if identifier not in before:
            name = a["physical"]["name"]
            yield Change("added", identifier, column=name, required=not a["physical"]["nullable"],
                         warning=warning(name), **base)
    if _keys(old) != _keys(new):
        yield Change("key_changed", old["id"], **base)


def classify(base: dict[str, dict], head: dict[str, dict]) -> list[Change]:
    """base and head map file path to model."""
    before = {m["id"]: (path, m) for path, m in base.items()}
    after = {m["id"]: (path, m) for path, m in head.items()}
    changes = []
    for identifier in sorted(before.keys() | after.keys()):
        if identifier not in after:
            path, model = before[identifier]
            changes.append(Change("object_dropped", identifier, identifier, _fqn(model), path))
        elif identifier not in before:
            path, model = after[identifier]
            changes.append(Change("object_added", identifier, identifier, _fqn(model), path))
        else:
            (_, old), (path, new) = before[identifier], after[identifier]
            if _fqn(old) != _fqn(new):
                changes.append(Change("object_renamed", identifier, identifier, _fqn(old), path,
                                      detail=f"now {_fqn(new)}"))
            changes += _attribute_changes(old, new, path)
    return changes
