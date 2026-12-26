import json
import re
from pathlib import Path

RULESETS = Path(__file__).parent.parent / ".github" / "rulesets"
NAMES = {"log-history", "log-writers", "model-integrity", "review-gate"}


def load():
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(RULESETS.glob("*.json"))}


def test_the_four_rulesets_are_defined_as_files():
    found = load()
    assert set(found) == NAMES
    for name, data in found.items():
        assert data["name"] == name and data["target"] and data["enforcement"] and data["rules"], name


# Ids differ in every organization, so the files carry placeholders that
# `python -m tools.configure --render-rulesets DIR` fills in from GitHub.
def test_no_file_holds_an_organizations_numeric_id():
    for name, data in load().items():
        text = json.dumps(data)
        assert not re.search(r"\b\d{6,}\b", text), name
    assert "{{da_team_id}}" in json.dumps(load()["review-gate"])
    assert "{{app_id}}" in json.dumps(load()["model-integrity"])
    assert "{{app_id}}" in json.dumps(load()["log-writers"])
