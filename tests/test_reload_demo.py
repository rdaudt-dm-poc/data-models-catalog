import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "reload-demo.sh"
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")
TAG = "demo-baseline-2026-12-24"


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


@pytest.fixture
def repo(tmp_path):
    """A small models repository with a baseline tag, then a later commit that changes models/."""
    r = tmp_path / "repo"
    (r / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, r / "scripts" / "reload-demo.sh")
    (r / "app.pin").write_text("repo: x/y\nsha: " + "0" * 40 + "\n", encoding="utf-8")
    (r / "README.md").write_text("readme\n", encoding="utf-8")
    models = r / "models" / "sqlserver" / "DB"
    models.mkdir(parents=True)
    (models / "A.yaml").write_text("id: a\n", encoding="utf-8")
    (models / "B.yaml").write_text("id: b\n", encoding="utf-8")
    git(r, "init", "-q", "-b", "main")
    git(r, "config", "user.email", "t@example.com")
    git(r, "config", "user.name", "t")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "baseline")
    git(r, "tag", "-a", TAG, "-m", "baseline")
    (models / "A.yaml").write_text("id: a\nchanged: true\n", encoding="utf-8")
    (models / "B.yaml").unlink()
    (models / "C.yaml").write_text("id: c\n", encoding="utf-8")
    (r / "README.md").write_text("readme, later\n", encoding="utf-8")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "demo changes")
    return r


def run(repo, *args):
    return subprocess.run([BASH, "scripts/reload-demo.sh", *args], cwd=repo, capture_output=True, text=True)


def models_of(repo):
    base = repo / "models"
    return {str(p.relative_to(base)).replace("\\", "/"): p.read_text(encoding="utf-8")
            for p in sorted(base.rglob("*")) if p.is_file()}


def test_reload_replaces_models_with_the_tag(repo):
    done = run(repo)

    assert done.returncode == 0, done.stderr
    assert models_of(repo) == {"sqlserver/DB/A.yaml": "id: a\n", "sqlserver/DB/B.yaml": "id: b\n"}
    assert git(repo, "branch", "--show-current").startswith("demo/reload-")
    assert git(repo, "status", "--porcelain") == ""
    assert TAG in done.stdout


def test_reload_leaves_files_outside_models_alone(repo):
    run(repo)

    assert (repo / "README.md").read_text(encoding="utf-8") == "readme, later\n"
    assert (repo / "app.pin").exists()


def test_reload_refuses_a_dirty_tree(repo):
    (repo / "README.md").write_text("edited\n", encoding="utf-8")
    before = models_of(repo)

    done = run(repo)

    assert done.returncode == 1
    assert "uncommitted" in done.stderr
    assert models_of(repo) == before and git(repo, "branch", "--show-current").strip() == "main"


def test_reload_refuses_an_untracked_file_in_models(repo):
    (repo / "models" / "sqlserver" / "DB" / "Mine.yaml").write_text("id: mine\n", encoding="utf-8")

    done = run(repo)

    assert done.returncode == 1 and "Mine.yaml" in done.stderr
    assert (repo / "models" / "sqlserver" / "DB" / "Mine.yaml").exists()


def test_reload_without_a_tag_stops_with_a_clear_message(repo):
    git(repo, "tag", "-d", TAG)

    done = run(repo)

    assert done.returncode == 1
    assert "demo-baseline" in done.stderr and "no baseline" in done.stderr.lower()
    assert git(repo, "branch", "--show-current").strip() == "main"


def test_reload_with_a_named_tag_that_does_not_exist_stops(repo):
    done = run(repo, "--tag", "demo-baseline-1999-01-01")

    assert done.returncode == 1 and "demo-baseline-1999-01-01" in done.stderr


def test_reload_is_idempotent(repo):
    run(repo)
    branch = git(repo, "branch", "--show-current")
    head = git(repo, "rev-parse", "HEAD")

    done = run(repo)

    assert done.returncode == 0 and "already" in done.stdout.lower()
    assert git(repo, "rev-parse", "HEAD") == head and git(repo, "branch", "--show-current") == branch


def test_reload_refuses_outside_the_models_repository(tmp_path):
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts" / "reload-demo.sh")
    git(tmp_path, "init", "-q")

    done = run(tmp_path)

    assert done.returncode == 1 and "models repository" in done.stderr


def test_both_reload_scripts_exist():
    assert SCRIPT.is_file() and (ROOT / "scripts" / "reload-demo.ps1").is_file()
