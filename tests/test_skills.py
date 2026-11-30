import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parent.parent
SKILLS = ROOT / ".claude" / "skills"
AUTHORING = ["model-change", "impact-preview", "model-review", "open-model-pr", "da-decision"]
RULES = [r["id"] for r in yaml.safe_load((ROOT / "standards" / "rules.yaml").read_text(encoding="utf-8"))]


def read(path):
    return path.read_text(encoding="utf-8")


def documents():
    return [ROOT / "CLAUDE.md"] + [SKILLS / name / "SKILL.md" for name in AUTHORING]


def test_claude_md_names_every_skill():
    text = read(ROOT / "CLAUDE.md")
    assert not [name for name in AUTHORING if f"`{name}`" not in text]


@pytest.mark.parametrize("name", AUTHORING)
def test_skill_has_a_matching_name_and_a_trigger_description(name):
    front = yaml.safe_load(read(SKILLS / name / "SKILL.md").split("---\n")[1])
    assert front["name"] == name
    assert front["description"].startswith("Use when")


# standards/rules.yaml is the only place a rule is defined or numbered.
@pytest.mark.parametrize("path", documents(), ids=lambda p: p.parent.name)
def test_no_guidance_names_a_rule(path):
    assert not [rule for rule in RULES if rule in read(path)]


@pytest.mark.parametrize("path", documents(), ids=lambda p: p.parent.name)
def test_every_tool_a_document_runs_exists(path):
    for module in re.findall(r"-m (tools[\w.]*)", read(path)):
        target = ROOT / module.replace(".", "/")
        assert target.with_suffix(".py").is_file() or (target / "__main__.py").is_file(), module


def test_the_pull_request_template_does_not_justify_anything_by_itself():
    from tools.impact import justified
    assert not justified(read(ROOT / ".github" / "pull_request_template.md"))
