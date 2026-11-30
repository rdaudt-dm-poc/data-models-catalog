import subprocess

import pytest

from tools.check_parse import changed_models, parse_errors


def test_valid_yaml_has_no_errors():
    assert parse_errors({"models/a.yaml": "table: Customer\ncolumns: []\n"}) == []


def test_invalid_yaml_gives_one_message_naming_the_file():
    errors = parse_errors({"models/bad.yaml": "a: ["})

    assert len(errors) == 1
    assert "models/bad.yaml" in errors[0]


def test_python_object_tag_is_rejected_and_not_executed(tmp_path):
    marker = tmp_path / "executed"
    hostile = f"!!python/object/apply:os.mkdir ['{marker.as_posix()}']"

    errors = parse_errors({"models/evil.yaml": hostile})

    assert len(errors) == 1
    assert not marker.exists()


def test_no_files_has_no_errors():
    assert parse_errors({}) == []


def test_value_that_cannot_be_constructed_gives_a_message_not_a_crash():
    errors = parse_errors({"models/date.yaml": "d: 2026-13-45"})

    assert len(errors) == 1


def git(repo, *args, stdin=None):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=repo, input=stdin, capture_output=True, check=True,
    ).stdout.decode().strip()


def commit(repo, message):
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def stage(repo, path, content: bytes, mode="100644"):
    """Put a blob in the index without touching the working tree."""
    blob = git(repo, "hash-object", "-w", "--stdin", stdin=content)
    git(repo, "update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}")


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    stage(tmp_path, "models/old.yaml", b"table: Old\ncolumns: [a, b, c, d]\n")
    stage(tmp_path, "models/gone.yaml", b"table: Gone\n")
    return tmp_path


def test_only_added_or_changed_model_yaml_is_read(repo):
    base = commit(repo, "base")
    stage(repo, "models/Sales/new.yaml", b"table: New\n")
    stage(repo, "notes.yaml", b"a: [")
    stage(repo, "models/readme.md", b"text")
    head = commit(repo, "head")

    assert changed_models(base, head, repo) == {"models/Sales/new.yaml": "table: New\n"}


def test_deleted_file_is_skipped_and_renamed_file_is_read_at_its_new_path(repo):
    base = commit(repo, "base")
    git(repo, "update-index", "--force-remove", "models/gone.yaml")
    git(repo, "update-index", "--force-remove", "models/old.yaml")
    stage(repo, "models/renamed.yaml", b"table: Old\ncolumns: [a, b, c, d]\n")
    head = commit(repo, "head")

    assert list(changed_models(base, head, repo)) == ["models/renamed.yaml"]


def test_symlink_is_read_as_its_target_text_and_not_followed(repo):
    base = commit(repo, "base")
    stage(repo, "models/link.yaml", b"/etc/passwd", mode="120000")
    head = commit(repo, "head")

    assert changed_models(base, head, repo) == {"models/link.yaml": "/etc/passwd"}


def test_bytes_that_are_not_utf8_give_a_message(repo):
    base = commit(repo, "base")
    stage(repo, "models/binary.yaml", b"table: \xff\xfe\n")
    head = commit(repo, "head")

    errors = parse_errors(changed_models(base, head, repo))

    assert len(errors) == 1
    assert "models/binary.yaml" in errors[0]
