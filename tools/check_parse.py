"""Read model files from git objects and check that they parse."""

import subprocess

import yaml


def parse_errors(files: dict[str, str]) -> list[str]:
    """Map of path -> content in; one message per file that does not parse."""
    errors = []
    for path, content in files.items():
        try:
            yaml.safe_load(content)
        except Exception as error:  # safe_load also raises ValueError, RecursionError
            reason = " ".join(str(error).split())
            errors.append(f"{path}: {reason}")
    return errors


def load_change(base: str, head: str) -> tuple[dict[str, str], dict[str, str]]:
    """Model files where the branch left base, and at head."""
    fork_point = subprocess.run(
        ["git", "merge-base", base, head], capture_output=True, check=True, text=True
    ).stdout.strip()
    return model_files(fork_point), model_files(head)


def model_files(head: str, repo=".") -> dict[str, str]:
    """Every file under models/ at the given commit, read from git objects.

    Nothing is written to disk, so a symlink is only ever its target text.
    """

    def git(*args: str) -> bytes:
        return subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, check=True
        ).stdout

    names = git("ls-tree", "-r", "-z", "--name-only", head, "--", "models")
    return {
        path: git("cat-file", "blob", f"{head}:{path}").decode("utf-8", "surrogateescape")
        for path in names.decode("utf-8", "surrogateescape").split("\0")
        if path
    }
