"""Check that changed model files parse. File content is data: never executed.

Usage: python tools/check_parse.py BASE_SHA HEAD_SHA
"""

import subprocess
import sys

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


def changed_models(base: str, head: str, repo=".") -> dict[str, str]:
    """Model files added or changed between base and head, read from git objects.

    Nothing is written to disk, so a symlink is only ever its target text.
    """

    def git(*args: str) -> bytes:
        return subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, check=True
        ).stdout

    names = git(
        "diff", "--name-only", "--diff-filter=d", "-z", f"{base}...{head}", "--", "models"
    )
    return {
        path: git("cat-file", "blob", f"{head}:{path}").decode("utf-8", "surrogateescape")
        for path in names.decode("utf-8", "surrogateescape").split("\0")
        if path.endswith(".yaml")
    }


def main() -> int:
    base, head = sys.argv[1:3]
    files = changed_models(base, head)
    errors = parse_errors(files)
    print(f"Checked {len(files)} model file(s), {len(errors)} with errors.")
    for error in errors:
        print(ascii(error))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
