"""Regenerate models/ and lineage/lineage.json from SQL Server. Run by a DA.

Usage: python -m tools.extract [SERVER]

This overwrites models/ in the models repository (the current directory's repository,
or DMC_MODELS_ROOT) and lineage/lineage.json in the app. Hand edits made since the last extraction are lost.
"""

import datetime
import json
import shutil
import sys
from pathlib import Path

import yaml

from tools.extract import catalog
from tools.extract.build import PREFIXES, build_lineage, build_models, dump_yaml
from tools.paths import APP_ROOT, models_root
from tools.validate import model_errors

HERE = Path(__file__).parent


def write(root: Path, path: str, content: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")


def main() -> int:
    server = sys.argv[1] if len(sys.argv) > 1 else "localhost"
    names = yaml.safe_load((HERE / "logical_names.yaml").read_text(encoding="utf-8"))
    synthetic = json.loads((HERE / "synthetic_lineage.json").read_text(encoding="utf-8"))

    catalogs = [catalog.read(server, database) for database in PREFIXES]
    files = {}
    for each in catalogs:
        models = build_models(each, names)
        files.update({path: dump_yaml(model) for path, model in models.items()})
        kinds = [model["kind"] for model in models.values()]
        print(f"{each['database']}: {kinds.count('table')} tables, {kinds.count('view')} views")

    errors = model_errors(files)
    if errors:
        print("\n".join(errors[:20]))
        return 1
    lineage = build_lineage(catalogs, synthetic, datetime.date.today())

    models = models_root()
    shutil.rmtree(models / "models", ignore_errors=True)
    for path, content in files.items():
        write(models, path, content)
    write(APP_ROOT, "lineage/lineage.json", json.dumps(lineage, indent=2) + "\n")
    real = sum(not edge["synthetic"] for edge in lineage["edges"])
    print(f"lineage: {real} real edges, {len(lineage['edges']) - real} synthetic, "
          f"{len(lineage['consumers'])} synthetic consumers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
