"""Mermaid ERD of the changed objects. Every name comes from the PR, so all are sanitised."""

import re

LIMIT = 8  # objects drawn


def _name(text: str) -> str:
    return re.sub(r"\W", "_", text)


def _type(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_()\[\]-]", "", text.replace(",", "_"))


def _entity(model) -> str:
    return _name(f"{model['physical']['schema']}_{model['physical']['name']}")


def mermaid(changes, base: dict[str, dict], head: dict[str, dict]) -> str:
    if not changes:
        return ""
    old = {m["id"]: m for m in base.values()}
    new = {m["id"]: m for m in head.values()}
    marks = {}
    for change in changes:
        marks.setdefault(change.element, []).append(change.kind.replace("_", " "))

    lines = ["erDiagram"]
    for identifier in list(dict.fromkeys(c.object_id for c in changes))[:LIMIT]:
        model = new.get(identifier) or old[identifier]
        attributes = {a["id"]: a for a in old.get(identifier, {}).get("attributes", [])}
        attributes.update({a["id"]: a for a in model["attributes"]})
        keys = set(model.get("keys", {}).get("primary", []))
        shown = [a for i, a in attributes.items() if i in marks or a["physical"]["name"] in keys]
        lines.append(f"    {_entity(model)} {{")
        for a in shown:
            comment = ", ".join(marks.get(a["id"], []))
            suffix = f' "{comment}"' if comment else ""
            lines.append(f"        {_type(a['physical']['type'])} {_name(a['physical']['name'])}{suffix}")
        lines.append("    }")
        for relationship in model.get("relationships", []):
            target = new.get(relationship["to"]) or old.get(relationship["to"])
            if target:
                label = _name("_".join(relationship["columns"]))
                lines.append(f'    {_entity(model)} }}o--|| {_entity(target)} : "{label}"')
    return "\n".join(lines) + "\n"
