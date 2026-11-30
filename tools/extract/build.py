"""Turn catalog rows into model files and view lineage. No database access here.

A catalog is {"database", "objects", "dependencies"} as returned by catalog.read.
"""

import re

import yaml

PREFIXES = {"AdventureWorks2019": "aw2019", "AdventureWorksDW2019": "awdw2019"}
SERVICE = "local-sqlserver"  # placeholder until the OpenMetadata service name is known


def _words(name: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    return [word for word in re.split(r"[^A-Za-z0-9]+", spaced) if word]


def snake(name: str) -> str:
    return "_".join(_words(name)).lower()


def logical_name(name: str) -> str:
    words = _words(name)
    if len(words) > 1 and words[0] == "v":
        words = words[1:]
    return " ".join(
        "Identifier" if word.lower() == "id" else word[0].upper() + word[1:] for word in words
    )


def type_text(name: str, max_length: int, precision: int, scale: int) -> str:
    if name in ("char", "varchar", "binary", "varbinary", "nchar", "nvarchar"):
        if max_length == -1:
            return f"{name}(max)"
        # nchar and nvarchar report bytes, two per character
        return f"{name}({max_length // 2 if name.startswith('n') else max_length})"
    if name in ("decimal", "numeric"):
        return f"{name}({precision},{scale})"
    return name


def _object_id(database: str, schema: str, name: str) -> str:
    return f"{PREFIXES[database]}.{snake(schema)}.{snake(name)}"


def _relationships(database: str, obj: dict) -> list[dict]:
    targets = [fk["to"] for fk in obj["foreign_keys"]]
    primary = set(obj["primary_key"])
    unique_sets = [set(key) for key in [obj["primary_key"], *obj["unique"]] if key]
    result = []
    for fk in obj["foreign_keys"]:
        columns = set(fk["columns"])
        identifier = f"{PREFIXES[database]}.rel.{snake(obj['name'])}__{snake(fk['to'][1])}"
        if targets.count(fk["to"]) > 1:
            identifier += "__" + "_".join(snake(c) for c in fk["columns"])
        result.append({
            "id": identifier,
            "to": _object_id(database, *fk["to"]),
            "columns": dict(fk["columns"]),
            "cardinality": "one-to-one" if columns in unique_sets else "many-to-one",
            "identifying": columns <= primary,
        })
    return sorted(result, key=lambda r: r["id"])


def _clean_sql(sql: str) -> str:
    lines = [line.rstrip() for line in sql.replace("\r\n", "\n").replace("\t", "    ").split("\n")]
    return "\n".join(lines).strip() + "\n"


def build_models(catalog: dict, logical_names: dict[str, str]) -> dict[str, dict]:
    """Map of file path -> model for every table and view in the catalog."""
    database = catalog["database"]
    known = {(o["schema"], o["name"]) for o in catalog["objects"]}
    warehouse = database.endswith("DW2019")
    models = {}
    for obj in catalog["objects"]:
        schema, name = obj["schema"], obj["name"]
        identifier = _object_id(database, schema, name)
        model = {
            "id": identifier,
            "kind": obj["kind"],
            "logical": {
                "name": logical_names.get(f"{database}.{schema}.{name}", logical_name(name)),
                "description": (obj["description"] or "").strip(),
            },
            "physical": {"platform": "sqlserver", "service": SERVICE,
                         "database": database, "schema": schema, "name": name},
            "owner": "dw-team" if warehouse else f"{schema.lower()}-team",
            "subject_area": "Warehouse" if warehouse else schema,
            "attributes": [{
                "id": f"{identifier}.{snake(c['name'])}",
                "logical": {"name": logical_name(c["name"]),
                            "description": (c["description"] or "").strip()},
                "physical": {
                    "name": c["name"],
                    "type": type_text(c["type"], c["max_length"], c["precision"], c["scale"]),
                    "nullable": c["nullable"],
                },
                "classification": "unclassified",
            } for c in obj["columns"]],
            "keys": {"primary": list(obj["primary_key"]),
                     "unique": [list(key) for key in obj["unique"]]},
            "indexes": [dict(index) for index in obj["indexes"]],
            "relationships": _relationships(database, obj),
        }
        if obj["kind"] == "view":
            model["depends_on"] = sorted({
                _object_id(database, ref_schema, ref_name)
                for view_schema, view_name, ref_schema, ref_name in catalog["dependencies"]
                if (view_schema, view_name) == (schema, name)
                and (ref_schema, ref_name) in known and (ref_schema, ref_name) != (schema, name)
            })
            model["sql"] = _clean_sql(obj["sql"])
        models[f"models/{database}/{schema}/{name}.yaml"] = model
    return models


def build_lineage(catalogs: list[dict], synthetic: dict, generated_at) -> dict:
    """View dependencies (real) followed by hand-defined edges and consumers (synthetic)."""
    known, edges = set(), set()
    for catalog in catalogs:
        database = catalog["database"]
        names = {(o["schema"], o["name"]) for o in catalog["objects"]}
        views = {(o["schema"], o["name"]) for o in catalog["objects"] if o["kind"] == "view"}
        known |= {f"{database}.{schema}.{name}" for schema, name in names}
        edges |= {
            (f"{database}.{rs}.{rn}", f"{database}.{vs}.{vn}")
            for vs, vn, rs, rn in catalog["dependencies"]
            if (vs, vn) in views and (rs, rn) in names and (rs, rn) != (vs, vn)
        }

    used = [end for edge in synthetic["edges"] for end in (edge["from"], edge["to"])]
    used += [consumer["reads"] for consumer in synthetic["consumers"]]
    unknown = sorted(set(used) - known)
    if unknown:
        raise ValueError(f"lineage names objects that no model defines: {', '.join(unknown)}")

    columns = {f"{c['database']}.{o['schema']}.{o['name']}": {col["name"] for col in o["columns"]}
               for c in catalogs for o in c["objects"]}
    for edge in synthetic["edges"]:
        for source, target in edge.get("columns", []):
            for end, column in ((edge["from"], source), (edge["to"], target)):
                if column not in columns[end]:
                    raise ValueError(f"lineage names a column that does not exist: {end}.{column}")

    real = [{"from": source, "to": target,
             "source": "sys.sql_expression_dependencies", "synthetic": False}
            for source, target in sorted(edges)]
    return {
        "generated_at": generated_at.isoformat(),
        "edges": real + [{**edge, "synthetic": True} for edge in synthetic["edges"]],
        "consumers": [{**consumer, "synthetic": True} for consumer in synthetic["consumers"]],
    }


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def _text(dumper, value):
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _text)


def dump_yaml(model: dict) -> str:
    return yaml.dump(model, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=100)
