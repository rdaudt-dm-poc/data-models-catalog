"""Where things are, now that the app and the models can be in different repositories.

APP_ROOT is the checkout the tools run from: standards, schema, lineage and
people are read from there. models_root() is the repository whose models and
git history the tools work on. When one repository holds both, they are the same.
"""

import os
import re
import subprocess
from pathlib import Path

APP_ROOT = Path(__file__).parent.parent

_SHA = re.compile(r"[0-9a-f]{40}")


def models_root() -> Path:
    """DMC_MODELS_ROOT if set, else the repository of the current directory, else APP_ROOT."""
    named = os.environ.get("DMC_MODELS_ROOT")
    if named:
        return Path(named).resolve()
    done = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                          capture_output=True, text=True)
    return Path(done.stdout.strip()).resolve() if done.returncode == 0 and done.stdout.strip() else APP_ROOT


def read_pin(path: Path) -> dict[str, str]:
    """app.pin: `repo:`, `sha:` (a full commit id, never a branch) and an optional `tag:` label."""
    pin = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition(":")
        if key.strip() and not key.lstrip().startswith("#"):
            pin[key.strip()] = value.strip()
    if not pin.get("repo"):
        raise ValueError(f"{path}: repo is missing")
    if not _SHA.fullmatch(pin.get("sha", "")):
        raise ValueError(f"{path}: sha must be a full 40-character lowercase commit id")
    return pin


def pin_warning(models: Path, app: Path = APP_ROOT) -> str | None:
    """A sentence when the app checkout is not at the commit app.pin names, else None."""
    pin_file = Path(models) / "app.pin"
    if not pin_file.is_file():
        return None
    wanted = read_pin(pin_file)["sha"]
    done = subprocess.run(["git", "rev-parse", "HEAD"], cwd=app, capture_output=True, text=True)
    actual = done.stdout.strip() if done.returncode == 0 else "unknown"
    if actual == wanted:
        return None
    return (f"The app is at {actual[:12]} but app.pin names {wanted[:12]}. "
            "Run scripts/bootstrap to match it.")
