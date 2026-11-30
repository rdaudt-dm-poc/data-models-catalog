"""One check per deterministic rule, registered by rule ID.

Each check takes (model, index, rule) and yields (element id, message). index maps
object ids to models. The message names the offending value, so that renaming one
bad name to another counts as a new violation.
"""

import re

CHECKS = {}


def check(rule_id):
    def register(function):
        CHECKS[rule_id] = function
        return function
    return register


def _words(name: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    return [word for word in re.split(r"[^A-Za-z0-9]+", spaced) if word]


def _pascal(name: str) -> bool:
    return re.fullmatch(r"[A-Z][A-Za-z0-9]*", name) is not None


def _tables(model):
    return model["kind"] == "table"


def _columns(model):
    return [(a, a["physical"]["name"]) for a in model["attributes"]]


@check("N-01")
def table_name(model, index, rule):
    name = model["physical"]["name"]
    if not _tables(model):
        return
    plural = name.endswith("s") and not name.endswith(("ss", "us", "is"))
    if not _pascal(name) or plural:
        yield model["id"], f"table name {name} is not a PascalCase singular noun"


@check("N-02")
def column_name(model, index, rule):
    for attribute, name in _columns(model):
        if not _pascal(name):
            yield attribute["id"], f"column name {name} is not PascalCase letters and digits"


@check("N-03")
def primary_key_name(model, index, rule):
    primary = model.get("keys", {}).get("primary", [])
    if not _tables(model) or len(primary) != 1:
        return
    expected = re.sub(r"Header$", "", model["physical"]["name"]) + "ID"
    if primary[0] != expected:
        element = next((a["id"] for a, name in _columns(model) if name == primary[0]), model["id"])
        yield element, f"primary key {primary[0]} should be named {expected}"


@check("N-04")
def foreign_key_name(model, index, rule):
    for relationship in model.get("relationships", []):
        for source, target in relationship["columns"].items():
            if not source.lower().endswith(target.lower()):
                yield relationship["id"], f"column {source} does not carry the key name {target}"


@check("N-05")
def abbreviations_and_reserved_words(model, index, rule):
    params = rule["params"]
    short = {a.lower() for a in params["abbreviations"]} - {a.lower() for a in params["approved"]}
    reserved = {word.lower() for word in params["reserved"]}
    names = [(model["id"], model["physical"]["name"])]
    names += [(a["id"], name) for a, name in _columns(model)]
    for element, name in names:
        if name.lower() in reserved:
            yield element, f"{name} is a reserved word"
        for word in _words(name):
            if word.lower() in short:
                yield element, f"{name} uses the abbreviation {word}"


@check("D-01")
def description_present(model, index, rule):
    if not model["logical"]["description"].strip():
        yield model["id"], f"{model['physical']['name']} has no description"
    for attribute, name in _columns(model):
        if not attribute["logical"]["description"].strip():
            yield attribute["id"], f"column {name} has no description"


@check("K-01")
def primary_key_present(model, index, rule):
    if _tables(model) and not model.get("keys", {}).get("primary"):
        yield model["id"], f"table {model['physical']['name']} has no primary key"


@check("K-02")
def relationship_columns(model, index, rule):
    def types(of):
        return {name: a["physical"]["type"] for a, name in _columns(of)}

    for relationship in model.get("relationships", []):
        target = index.get(relationship["to"])
        if target is None:
            continue  # model-schema reports references to missing objects
        own, other = types(model), types(target)
        for source, referenced in relationship["columns"].items():
            if source not in own or referenced not in other:
                yield relationship["id"], f"column pair {source} to {referenced} does not exist"
            elif own[source] != other[referenced]:
                yield relationship["id"], (
                    f"{source} is {own[source]} but {referenced} is {other[referenced]}")


@check("T-01")
def deprecated_type(model, index, rule):
    for attribute, name in _columns(model):
        if attribute["physical"]["type"].lower() in rule["params"]["types"]:
            yield attribute["id"], f"column {name} uses {attribute['physical']['type']}"


@check("T-02")
def flag_name(model, index, rule):
    for attribute, name in _columns(model):
        if attribute["physical"]["type"] == "bit" and not name.endswith("Flag"):
            yield attribute["id"], f"yes/no column {name} does not end in Flag"


@check("C-01")
def personal_information(model, index, rule):
    personal = tuple(n.lower() for n in rule["params"]["names"])
    for attribute, name in _columns(model):
        if name.lower().endswith(personal) and attribute["classification"] != "pii":
            yield attribute["id"], f"column {name} holds personal data but is not classified pii"
