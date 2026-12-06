import subprocess
import sys

import pytest

from tools import paths, preview as preview_module

SHA = "a" * 40


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                   cwd=repo, check=True, capture_output=True)


@pytest.fixture
def models_repo(tmp_path):
    """A repository that holds models and none of the app, as after the split."""
    repo = tmp_path / "models-repo"
    (repo / "models" / "DB" / "S").mkdir(parents=True)
    git(repo, "init", "-b", "main")
    return repo


def test_app_root_is_where_the_tools_are():
    assert (paths.APP_ROOT / "tools" / "paths.py").is_file()


def test_the_environment_names_the_models_repository(monkeypatch, tmp_path):
    monkeypatch.setenv("DMC_MODELS_ROOT", str(tmp_path))
    assert paths.models_root() == tmp_path.resolve()


def test_the_models_repository_is_the_one_the_tools_run_in(monkeypatch, models_repo):
    monkeypatch.delenv("DMC_MODELS_ROOT", raising=False)
    monkeypatch.chdir(models_repo / "models")
    assert paths.models_root() == models_repo.resolve()


def test_outside_any_models_repository_the_app_root_is_used(monkeypatch, tmp_path):
    monkeypatch.delenv("DMC_MODELS_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)
    assert paths.models_root() == paths.APP_ROOT


def test_a_pin_names_the_repository_and_an_exact_commit(tmp_path):
    pin = tmp_path / "app.pin"
    pin.write_text(f"repo: owner/app\nsha: {SHA}\ntag: v0.1.0\n", encoding="utf-8")
    assert paths.read_pin(pin) == {"repo": "owner/app", "sha": SHA, "tag": "v0.1.0"}


@pytest.mark.parametrize("sha", ["main", "abc123", "A" * 40, "g" * 40, SHA + "0"])
def test_a_pin_must_be_a_full_lowercase_commit_id(tmp_path, sha):
    pin = tmp_path / "app.pin"
    pin.write_text(f"repo: owner/app\nsha: {sha}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="sha"):
        paths.read_pin(pin)


def test_a_pin_must_name_a_repository(tmp_path):
    pin = tmp_path / "app.pin"
    pin.write_text(f"sha: {SHA}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="repo"):
        paths.read_pin(pin)


def test_no_pin_means_no_warning(tmp_path):
    assert paths.pin_warning(tmp_path, tmp_path) is None


def commit_in(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    git(app, "init", "-b", "main")
    (app / "x").write_text("x", encoding="utf-8")
    git(app, "add", ".")
    git(app, "commit", "-m", "x")
    return app, subprocess.run(["git", "rev-parse", "HEAD"], cwd=app, check=True,
                               capture_output=True, text=True).stdout.strip()


def test_the_app_at_the_pinned_commit_gives_no_warning(models_repo, tmp_path):
    app, head = commit_in(tmp_path)
    (models_repo / "app.pin").write_text(f"repo: o/a\nsha: {head}\n", encoding="utf-8")
    assert paths.pin_warning(models_repo, app) is None


def test_the_app_at_another_commit_is_reported(models_repo, tmp_path):
    app, head = commit_in(tmp_path)
    (models_repo / "app.pin").write_text(f"repo: o/a\nsha: {SHA}\n", encoding="utf-8")
    warning = paths.pin_warning(models_repo, app)
    assert SHA[:12] in warning and head[:12] in warning and "bootstrap" in warning


def test_preview_runs_against_the_models_repository_not_the_app(monkeypatch, models_repo, capsys):
    """The tools come from the app, the models and git history from the current directory."""
    model = (paths.APP_ROOT / "models" / "AdventureWorks2019" / "Sales" / "CreditCard.yaml")
    target = models_repo / "models" / "DB" / "S" / "CreditCard.yaml"
    target.write_text(model.read_text(encoding="utf-8"), encoding="utf-8")
    git(models_repo, "add", ".")
    git(models_repo, "commit", "-m", "base")
    target.write_text(target.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")

    monkeypatch.delenv("DMC_MODELS_ROOT", raising=False)
    monkeypatch.chdir(models_repo)
    monkeypatch.setattr(sys, "argv", ["preview", "--base", "HEAD"])
    preview_module.main()
    assert "models/DB/S/CreditCard.yaml" in capsys.readouterr().out
