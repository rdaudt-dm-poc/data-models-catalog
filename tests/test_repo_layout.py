from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


# The app lives in its own repository and is pinned by app.pin: nothing of it belongs here.
# The one file of settings that belongs to this deployment, not to the app, is config/project.yaml.
DEPLOYMENT_FILES = {ROOT / "config" / "project.yaml"}


@pytest.mark.parametrize("name", ["tools", "standards", "schema", "lineage", "config",
                                  "requirements.txt", "pytest.ini", ".claude/skills"])
def test_the_app_is_not_in_this_repository(name):
    tracked = [p for p in ROOT.joinpath(name).rglob("*") if p.is_file()] if ROOT.joinpath(name).is_dir() \
        else [ROOT / name] if ROOT.joinpath(name).is_file() else []
    assert not [p for p in tracked if p not in DEPLOYMENT_FILES]


def test_the_assistant_guidance_is_imported_from_the_pinned_app():
    text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert "@.app/authoring/CLAUDE.md" in text and "scripts/bootstrap" in text


# The import is missing until someone runs scripts/bootstrap, so the safety rules are repeated here.
def test_the_thin_guidance_keeps_the_rules_that_must_never_be_missing():
    text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    for rule in ("push to `main`", "outside `models/`", "`/decision`"):
        assert rule in text


def test_the_pull_request_template_stays_here_because_github_reads_it_from_this_repository():
    assert (ROOT / ".github" / "pull_request_template.md").is_file()


def test_the_bootstrap_scripts_exist():
    assert (ROOT / "scripts" / "bootstrap.sh").is_file() and (ROOT / "scripts" / "bootstrap.ps1").is_file()


def test_the_tools_and_skills_are_ignored_not_committed():
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").split()
    assert ".app/" in ignored and ".claude/skills/" in ignored and ".venv/" in ignored


def test_the_configure_launchers_run_the_apps_configure_tool():
    sh = (ROOT / "scripts" / "configure.sh").read_text(encoding="utf-8")
    ps = (ROOT / "scripts" / "configure.ps1").read_text(encoding="utf-8")
    for text in (sh, ps):
        assert "tools.configure" in text and "bootstrap" in text
    assert 'set -euo pipefail' in sh and '"$@"' in sh
    assert "ErrorActionPreference" in ps and "@args" in ps


def test_configure_sh_is_valid_shell():
    import subprocess
    from tests.test_workflows import BASH
    if BASH is None:
        return
    done = subprocess.run([BASH, "-n", str(ROOT / "scripts" / "configure.sh")], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
