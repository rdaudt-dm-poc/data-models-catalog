import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).parent.parent / ".github" / "workflows"


def trusted_workflows():
    found = []
    for path in sorted(WORKFLOWS.glob("*.yml")):
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
        triggers = workflow[True]  # YAML 1.1 reads the key "on" as true
        if "pull_request_target" in triggers:
            found.append(pytest.param(triggers["pull_request_target"], id=path.name))
    return found


# Checks attach to a commit, not to a pull request. A run for a PR against any
# other base would diff against that base and could turn the same commit green.
@pytest.mark.parametrize("trigger", trusted_workflows())
def test_trusted_workflow_runs_only_for_pull_requests_into_main(trigger):
    assert trigger.get("branches") == ["main"]


# The Actions event policy lets the files it lists run on pull_request_target only,
# so any other trigger in such a file fails at startup.
@pytest.mark.parametrize("path", sorted(WORKFLOWS.glob("*.yml")), ids=lambda p: p.name)
def test_a_trusted_workflow_has_no_other_trigger(path):
    triggers = yaml.safe_load(path.read_text(encoding="utf-8"))[True]
    if "pull_request_target" in triggers:
        assert list(triggers) == ["pull_request_target"]


def jobs(name):
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))["jobs"]


# The job that talks to the model holds the API key and nothing that can write.
def test_ai_job_holds_no_app_key_and_gives_the_model_no_tools():
    text = yaml.safe_dump(jobs("review.yml")["ai"], width=10000)
    assert "ANTHROPIC_API_KEY" in text
    assert "APP_PRIVATE_KEY" not in text and "create-github-app-token" not in text
    assert jobs("review.yml")["ai"]["permissions"] == {"contents": "read"}
    script = " ".join(step.get("run", "") for step in jobs("review.yml")["ai"]["steps"])
    assert '--tools ""' in script and "--bare" in script


def test_api_key_is_used_by_the_ai_job_only():
    for path in WORKFLOWS.glob("*.yml"):
        for name, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items():
            if "ANTHROPIC_API_KEY" in yaml.safe_dump(job):
                assert (path.name, name) == ("review.yml", "ai")


@pytest.mark.parametrize("path", sorted(WORKFLOWS.glob("*.yml")), ids=lambda p: p.name)
def test_actions_are_pinned_to_commits(path):
    for job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].values():
        for step in job["steps"]:
            if "uses" in step:
                assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", step["uses"]), step["uses"]


# Actions job names must differ from the required checks, which only the App reports.
def test_no_job_is_named_like_a_required_check():
    for path in WORKFLOWS.glob("*.yml"):
        for name, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items():
            assert not {name, job.get("name")} & {"model-schema", "standards", "ai-review"}


# Anyone can comment on a public repo: comment text is read by Python, never put in a script.
def test_comment_text_never_reaches_a_workflow_script():
    job = jobs("decision-reply.yml")["reply"]
    assert "startsWith(github.event.comment.body, '/decision')" in job["if"]
    assert "github.event.comment.body" not in yaml.safe_dump(job["steps"])


def test_decision_jobs_get_no_write_access_from_the_workflow_token():
    for job in [*jobs("decisions.yml").values(), *jobs("decision-reply.yml").values()]:
        assert job["permissions"] == {"contents": "read"}
        assert job["environment"] == "trusted"


# The checks run the app at the commit app.pin names on main, and nothing else.
def tool_jobs():
    found = []
    for path in sorted(WORKFLOWS.glob("*.yml")):
        if path.name == "tool-tests.yml":  # unprivileged: tests the PR's own code
            continue
        for name, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items():
            if "python -m tools." in yaml.safe_dump(job["steps"]):
                found.append(pytest.param(job["steps"], id=f"{path.name}:{name}"))
    return found


def assert_runs_the_pinned_app(steps):
    checkouts = [s for s in steps if s.get("uses", "").startswith("actions/checkout@")]
    models, app = checkouts[0], checkouts[-1]
    assert models["with"]["ref"] == "main" and "repository" not in models["with"]
    assert app is not models
    assert app["with"] == {"repository": "${{ steps.pin.outputs.repo }}",
                           "ref": "${{ steps.pin.outputs.sha }}",
                           "path": ".app", "persist-credentials": False}
    pin = next(s for s in steps if s.get("id") == "pin")
    assert steps.index(pin) < steps.index(app)
    assert "app.pin" in pin["run"] and "[0-9a-f]{40}" in pin["run"]
    # The current directory must not shadow the pinned app on sys.path.
    assert "PYTHONSAFEPATH=1" in pin["run"] and "PYTHONPATH=$GITHUB_WORKSPACE/.app" in pin["run"]
    install = next(s for s in steps if "pip install" in s.get("run", ""))
    assert "-r .app/requirements.txt" in install["run"] and "tools.__file__" in install["run"]
    assert steps.index(app) < steps.index(install)


@pytest.mark.parametrize("steps", tool_jobs())
def test_a_job_that_runs_tools_runs_the_pinned_app(steps):
    assert_runs_the_pinned_app(steps)


# A pull request's code must never be what a trusted job executes.
@pytest.mark.parametrize("path", sorted(WORKFLOWS.glob("*.yml")), ids=lambda p: p.name)
def test_no_checkout_takes_its_ref_from_the_event(path):
    for job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].values():
        for step in job["steps"]:
            if step.get("uses", "").startswith("actions/checkout@"):
                assert "github.event" not in str(step.get("with", {}).get("ref", ""))
                assert "github.event" not in str(step.get("with", {}).get("repository", ""))


# pin-review comments on a PR with the workflow token only: no secrets, no environment.
def test_pin_review_runs_for_app_pin_changes_and_can_only_comment():
    workflow = yaml.safe_load((WORKFLOWS / "pin-review.yml").read_text(encoding="utf-8"))
    trigger = workflow[True]["pull_request_target"]
    assert trigger["paths"] == ["app.pin"] and trigger["branches"] == ["main"]
    job = workflow["jobs"]["comment"]
    assert job["permissions"] == {"contents": "read", "pull-requests": "write"}
    assert "environment" not in job and "secrets." not in yaml.safe_dump(job)


# The ERD preview. The build job runs the pinned app over the PR's files, as data, with
# a read-only token. The jobs that can write run no app code and no PR-supplied code,
# and no PR-controlled text reaches a script.
FORK_GUARD = "github.event.pull_request.head.repo.full_name == github.repository"
PR_TEXT = re.compile(r"github\.event\.pull_request\.(title|body|head\.ref|head\.label)|github\.head_ref")


def preview_jobs():
    return jobs("erd-preview.yml")


def scripts(job):
    return [step.get("run", "") for step in job["steps"]]


def test_erd_preview_is_trusted_and_runs_for_the_four_pull_request_actions():
    workflow = yaml.safe_load((WORKFLOWS / "erd-preview.yml").read_text(encoding="utf-8"))
    assert workflow[True] == {"pull_request_target": {
        "branches": ["main"], "types": ["opened", "synchronize", "reopened", "closed"]}}
    assert workflow["permissions"] == {"contents": "read"}
    assert set(workflow["jobs"]) == {"build", "publish", "cleanup"}


def test_erd_preview_build_is_read_only_and_runs_the_pinned_app():
    build = preview_jobs()["build"]
    assert build["permissions"] == {"contents": "read"}
    assert "python -m tools.erd_html" in "\n".join(scripts(build))
    assert_runs_the_pinned_app(build["steps"])


@pytest.mark.parametrize("name", ["publish", "cleanup"])
def test_erd_preview_write_jobs_run_no_app_and_no_pr_code(name):
    job = preview_jobs()[name]
    assert job["permissions"] == {"contents": "write", "pull-requests": "write"}
    text = yaml.safe_dump(job, width=10000)
    for forbidden in (".app", "PYTHONPATH", "python", "pip install", "npm ", "pip ", "environment", "secrets."):
        assert forbidden not in text, forbidden


def test_only_the_write_jobs_of_erd_preview_hold_contents_write():
    for name, job in preview_jobs().items():
        assert (job["permissions"].get("contents") == "write") == (name in {"publish", "cleanup"})


def test_erd_preview_never_puts_pr_controlled_text_in_a_script():
    text = (WORKFLOWS / "erd-preview.yml").read_text(encoding="utf-8")
    assert not PR_TEXT.search(text)
    for job in preview_jobs().values():
        for script in scripts(job):
            assert "${{" not in script, script  # values reach scripts through env: only


def test_erd_preview_event_values_come_from_the_number_and_the_shas():
    allowed = {"github.event.pull_request.number", "github.event.pull_request.base.sha",
               "github.event.pull_request.head.sha"}
    text = (WORKFLOWS / "erd-preview.yml").read_text(encoding="utf-8")
    used = set(re.findall(r"github\.event\.[\w.]+", text))
    assert used - allowed <= {"github.event.pull_request.head.repo.full_name", "github.event.action"}


@pytest.mark.parametrize("name", ["build", "publish", "cleanup"])
def test_erd_preview_validates_the_number_before_using_it(name):
    job = preview_jobs()[name]
    first = next(s for s in job["steps"] if re.search(r"\$\{?PR\b", s.get("run", "")))
    assert "grep -Eq '^[0-9]+$'" in first["run"]
    line = next(l for l in first["run"].splitlines() if "$PR" in l or "${PR}" in l)
    assert "grep -Eq '^[0-9]+$'" in line and "exit 1" in line  # the first use is the check itself
    assert first["env"]["PR"] == "${{ github.event.pull_request.number }}"


@pytest.mark.parametrize("name", ["build", "publish"])
def test_erd_preview_validates_the_commit_ids_before_using_them(name):
    job = preview_jobs()[name]
    first = next(s for s in job["steps"] if "HEAD_SHA" in s.get("run", ""))
    assert "grep -Eq '^[0-9a-f]{40}$'" in first["run"]
    assert first["env"]["HEAD_SHA"] == "${{ github.event.pull_request.head.sha }}"


def test_erd_preview_jobs_skip_forks_and_split_on_closed():
    for name, job in preview_jobs().items():
        assert FORK_GUARD in job["if"], name
    assert "action != 'closed'" in preview_jobs()["build"]["if"]
    assert "action != 'closed'" in preview_jobs()["publish"]["if"]
    assert "action == 'closed'" in preview_jobs()["cleanup"]["if"]
    assert preview_jobs()["publish"]["needs"] == "build"


def test_erd_preview_concurrency():
    built = preview_jobs()
    assert built["build"]["concurrency"] == {
        "group": "erd-preview-build-${{ github.event.pull_request.number }}", "cancel-in-progress": True}
    for name in ("publish", "cleanup"):  # one writer on gh-pages at a time
        assert built[name]["concurrency"] == {"group": "erd-preview-publish", "cancel-in-progress": False}


def test_erd_preview_has_timeouts():
    assert [preview_jobs()[n]["timeout-minutes"] for n in ("build", "publish", "cleanup")] == [10, 5, 5]


@pytest.mark.parametrize("name", ["publish", "cleanup"])
def test_erd_preview_write_jobs_check_out_the_literal_gh_pages_branch(name):
    checkouts = [s for s in preview_jobs()[name]["steps"] if s.get("uses", "").startswith("actions/checkout@")]
    assert checkouts
    for step in checkouts:
        assert step["with"]["ref"] == "gh-pages" and "repository" not in step["with"]


def test_erd_preview_publish_checks_what_the_build_handed_over():
    publish = preview_jobs()["publish"]
    download = next(s for s in publish["steps"] if s.get("uses", "").startswith("actions/download-artifact@"))
    assert "run-id" not in download["with"] and "github-token" not in download["with"]
    check = next(s for s in publish["steps"] if "-type l" in s.get("run", "") or "%y" in s.get("run", ""))
    script = check["run"]
    assert "index.html" in script and "comment.md" in script and "26214400" in script
    assert "<!-- erd-preview -->" in script
    # no file or folder from the artifact is ever executed or sourced
    assert not re.search(r"(^|\s)(source|\.|bash|sh|eval)\s+\S*(erd-out|artifact)", "\n".join(scripts(publish)))


def test_erd_preview_comment_is_found_and_patched_like_the_review_comment():
    for name in ("publish", "cleanup"):
        text = "\n".join(scripts(preview_jobs()[name]))
        assert 'select(.user.login == "github-actions[bot]" and (.body | startswith("<!-- erd-preview -->")))' in text
        assert "-X PATCH" in text
    assert "ERD preview removed." in "\n".join(scripts(preview_jobs()["cleanup"]))


def test_erd_preview_root_index_is_built_from_validated_head_files_with_shell_only():
    for name in ("publish", "cleanup"):
        text = "\n".join(scripts(preview_jobs()[name]))
        assert "pr/*/head.txt" in text
        assert "[!0-9]" in text and "[0-9a-f]{7}" in text



# ---- the exact conditions, the step structure and the shell logic of erd-preview ----

FORK = "github.event.pull_request.head.repo.full_name == github.repository"
FRESH = "steps.fresh.outputs.go == 'true'"
BUILT = "needs.build.result == 'success'"


def step_of(job, key):
    return next(s for s in job["steps"] if s.get("id") == key or s.get("name") == key)


def test_erd_preview_job_conditions_are_exactly_these():
    built = preview_jobs()
    assert built["build"]["if"] == f"{FORK} && github.event.action != 'closed'"
    assert built["publish"]["if"] == (
        f"always() && needs.build.result != 'skipped' && {FORK} && github.event.action != 'closed'")
    assert built["cleanup"]["if"] == f"{FORK} && github.event.action == 'closed'"


def test_every_publish_step_after_the_fresh_check_is_gated_exactly():
    steps = preview_jobs()["publish"]["steps"]
    names = [s.get("id") or s.get("name") or s["uses"].split("@")[0] for s in steps]
    assert names == ["Check the event values", "fresh", "actions/download-artifact", "artifact", "branch",
                     "actions/checkout", "Start the gh-pages branch", "Update gh-pages",
                     "Post or update the comment"]
    assert "if" not in steps[0] and "if" not in steps[1]
    assert [s["if"] for s in steps[2:]] == [
        f"{FRESH} && {BUILT}",
        f"{FRESH} && {BUILT}",
        f"{FRESH} && {BUILT}",
        f"{FRESH} && {BUILT} && steps.branch.outputs.exists == 'true'",
        f"{FRESH} && {BUILT} && steps.branch.outputs.exists == 'false'",
        f"{FRESH} && {BUILT}",
        FRESH,  # the comment also says when the build failed; it touches no page
    ]


def test_cleanup_steps_use_the_branch_lookup_only():
    steps = preview_jobs()["cleanup"]["steps"]
    assert [s.get("if") for s in steps] == [
        None, None, "steps.branch.outputs.exists == 'true'", "steps.branch.outputs.exists == 'true'", None]


def test_uses_are_an_allowlist_per_job():
    allowed = {"build": {"actions/checkout", "actions/setup-python", "actions/upload-artifact"},
               "publish": {"actions/checkout", "actions/download-artifact"},
               "cleanup": {"actions/checkout"}}
    for name, job in preview_jobs().items():
        used = {s["uses"].split("@")[0] for s in job["steps"] if "uses" in s}
        assert used <= allowed[name], (name, used)


def test_build_checkouts_do_not_keep_credentials():
    for step in preview_jobs()["build"]["steps"]:
        if step.get("uses", "").startswith("actions/checkout@"):
            assert step["with"]["persist-credentials"] is False


def test_only_the_expected_files_are_copied_and_pushed():
    build = "\n".join(scripts(preview_jobs()["build"]))
    copies = [line.strip() for line in build.splitlines() if re.search(r"\bcp\b", line)]
    assert copies == ['cp comment.md "$RUNNER_TEMP/erd-out/comment.md"',
                      'if [ -f site/index.html ]; then cp site/index.html "$RUNNER_TEMP/erd-out/index.html"; fi']
    for name in ("publish", "cleanup"):
        text = "\n".join(scripts(preview_jobs()[name]))
        for line in re.findall(r"\bcp\b.*", text):
            assert line.strip() == 'cp "$RUNNER_TEMP/erd-out/index.html" "pr/$PR/index.html"'
        assert not re.search(r"--force|\+HEAD|push .*\+|git add (-A|\.|--all)|cp -[ra]|--mirror", text)
        pushes = [line.strip() for line in text.splitlines() if "git push" in line]
        assert len(pushes) == 1 and "git push origin HEAD:gh-pages;" in pushes[0]
        assert "git add pr index.html .nojekyll" in text
        assert "for attempt in 1 2 3; do" in text and '"$attempt" -lt 3' in text


def test_comments_are_sent_as_files_never_as_inline_fields():
    for name in ("publish", "cleanup"):
        text = "\n".join(scripts(preview_jobs()[name]))
        assert not re.search(r"-f\s+\"?body=", text)
        assert re.findall(r'-F "body=@[^"]+"', text)
        assert not re.search(r"-F\s+\"?body=[^@]", text)


# ---- the shell logic, run for real on scratch trees ----

def find_bash():
    for candidate in ("C:/Program Files/Git/bin/bash.exe", "/bin/bash", "/usr/bin/bash"):
        if Path(candidate).exists():
            return candidate
    return shutil.which("bash")


BASH = find_bash()
needs_bash = pytest.mark.skipif(BASH is None, reason="no bash on this machine")


def run_step(job, key, tmp, env=None, gh=None):
    """Run one step's script with bash in tmp, with a stub gh that is the only one on PATH."""
    with open(tmp / "step.sh", "w", newline="\n", encoding="utf-8") as handle:
        handle.write(step_of(preview_jobs()[job], key)["run"])
    (tmp / "bin").mkdir(exist_ok=True)
    stub = tmp / "bin" / "gh"
    with open(stub, "w", newline="\n", encoding="utf-8") as handle:
        handle.write("#!/bin/sh\n" + (gh or "exit 1\n"))
    stub.chmod(0o755)
    environ = {**os.environ, "RUNNER_TEMP": tmp.as_posix(), "GITHUB_OUTPUT": (tmp / "out.txt").as_posix(), "GITHUB_REPOSITORY": "o/r",
               "PATH": f"{tmp / 'bin'}{os.pathsep}{os.environ['PATH']}", **(env or {})}
    return subprocess.run([BASH, "-e", "step.sh"], cwd=tmp, env=environ, capture_output=True, text=True)


def output(tmp):
    path = tmp / "out.txt"
    return path.read_text(encoding="utf-8").split() if path.exists() else []


SHA = "0123456789abcdef0123456789abcdef01234567"


@needs_bash
@pytest.mark.parametrize("message, code, expected", [
    ("Branch not found (HTTP 404)", 1, ["exists=false"]),
    ("Not Found (HTTP 404)", 1, ["exists=false"]),
    ("gh: Resource not accessible by integration (HTTP 403)", 1, None),
    ("Server Error (HTTP 500)", 1, None),
    ("could not resolve host", 1, None),
])
@pytest.mark.parametrize("job", ["publish", "cleanup"])
def test_a_missing_gh_pages_branch_is_told_from_any_other_failure(tmp_path, job, message, code, expected):
    result = run_step(job, "branch", tmp_path, gh=f'echo "{message}" >&2\nexit {code}\n')
    if expected is None:  # fail, never start an orphan branch over one that may exist
        assert result.returncode != 0 and output(tmp_path) == []
    else:
        assert result.returncode == 0 and output(tmp_path) == expected


@needs_bash
@pytest.mark.parametrize("job", ["publish", "cleanup"])
def test_an_existing_gh_pages_branch_is_used(tmp_path, job):
    assert run_step(job, "branch", tmp_path, gh="echo gh-pages\n").returncode == 0
    assert output(tmp_path) == ["exists=true"]


@needs_bash
@pytest.mark.parametrize("answer, expected", [
    (f'echo "open {SHA}"', "go=true"),
    (f'echo "open {SHA[::-1]}"', "go=false"),   # a newer push
    (f'echo "closed {SHA}"', "go=false"),        # closed meanwhile
    ("exit 1", "go=false"),                      # the API failed: publish nothing
    ("echo ''", "go=false"),
])
def test_the_fresh_check_fails_closed(tmp_path, answer, expected):
    result = run_step("publish", "fresh", tmp_path, {"PR": "7", "HEAD_SHA": SHA}, gh=answer + "\n")
    assert result.returncode == 0 and output(tmp_path) == [expected]


def artifact_tree(tmp, files):
    root = tmp / "erd-out"
    root.mkdir()
    for name, content in files.items():
        (root / name).write_bytes(content)
    return root


GOOD_COMMENT = b"<!-- erd-preview -->\nERD preview: https://x.github.io/y/pr/7/\n"


@needs_bash
def test_the_artifact_check_accepts_the_exact_trees(tmp_path):
    artifact_tree(tmp_path, {"comment.md": GOOD_COMMENT, "index.html": b"<html>"})
    assert run_step("publish", "artifact", tmp_path).returncode == 0
    assert output(tmp_path) == ["page=true"]


@needs_bash
def test_the_artifact_check_accepts_a_comment_alone(tmp_path):
    artifact_tree(tmp_path, {"comment.md": GOOD_COMMENT})
    assert run_step("publish", "artifact", tmp_path).returncode == 0
    assert output(tmp_path) == ["page=false"]


@needs_bash
@pytest.mark.parametrize("files", [
    {"comment.md": GOOD_COMMENT, "index.html": b"x", "extra.txt": b"x"},
    {"index.html": b"x"},                                              # no comment
    {"comment.md": b"not the marker\n", "index.html": b"x"},
    {"comment.md": GOOD_COMMENT + b"x" * 70000, "index.html": b"x"},   # comment above 64 KB
    {"comment.md": GOOD_COMMENT, "index.html": b"x" * (26214400 + 1)},  # above 25 MB
    {"comment.md": GOOD_COMMENT, "index.htm": b"x"},
], ids=["extra-file", "no-comment", "no-marker", "big-comment", "big-page", "wrong-name"])
def test_the_artifact_check_refuses_anything_else(tmp_path, files):
    artifact_tree(tmp_path, files)
    assert run_step("publish", "artifact", tmp_path).returncode != 0


@needs_bash
def test_the_artifact_check_refuses_a_folder(tmp_path):
    root = artifact_tree(tmp_path, {"comment.md": GOOD_COMMENT})
    (root / "sub").mkdir()
    (root / "sub" / "index.html").write_bytes(b"x")
    assert run_step("publish", "artifact", tmp_path).returncode != 0


@needs_bash
def test_the_artifact_check_refuses_a_symlink(tmp_path):
    root = artifact_tree(tmp_path, {"comment.md": GOOD_COMMENT})
    target = tmp_path / "secret.txt"
    target.write_bytes(b"secret")
    try:
        os.symlink(target, root / "index.html")
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create a symlink here")
    assert run_step("publish", "artifact", tmp_path).returncode != 0


def git(*args, cwd, check=True):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd,
                          check=check, capture_output=True, text=True)


def make_pages(tmp, existing):
    """A bare origin with a gh-pages branch holding pr/<name>/head.txt files, and a clone at tmp/pages."""
    origin = tmp / "origin.git"
    git("init", "--bare", "-b", "gh-pages", str(origin), cwd=tmp)
    seed = tmp / "seed"
    git("init", "-b", "gh-pages", str(seed), cwd=tmp)
    (seed / "index.html").write_text("old\n")
    for name, head in existing.items():
        (seed / "pr" / name).mkdir(parents=True)
        (seed / "pr" / name / "head.txt").write_text(head + "\n")
        (seed / "pr" / name / "index.html").write_text("page\n")
    git("add", "-A", cwd=seed)
    git("commit", "-m", "seed", cwd=seed)
    git("push", str(origin), "gh-pages", cwd=seed)
    git("clone", "-b", "gh-pages", str(origin), str(tmp / "pages"), cwd=tmp)
    return origin


def published(origin):
    return git("--git-dir", str(origin), "ls-tree", "-r", "--name-only", "gh-pages", cwd=origin.parent).stdout.split()


def index_of(origin):
    return git("--git-dir", str(origin), "show", "gh-pages:index.html", cwd=origin.parent).stdout


OPEN_PRS = "echo 7\necho 12\n"  # open pull requests, as the stub gh lists them
EXISTING = {"3": "aaaaaaa", "12": "bbbbbbb", "x": "ccccccc", "5": "<script>"}


@needs_bash
def test_publish_replaces_its_folder_sweeps_closed_ones_and_rebuilds_the_index(tmp_path):
    origin = make_pages(tmp_path, EXISTING)
    artifact_tree(tmp_path, {"comment.md": GOOD_COMMENT, "index.html": b"<html>new"})
    env = {"PR": "7", "HEAD_SHA": SHA, "PAGE": "true", "GH_TOKEN": "t"}
    result = run_step("publish", "Update gh-pages", tmp_path, env, gh=OPEN_PRS)
    assert result.returncode == 0, result.stderr
    files = published(origin)
    assert "pr/7/index.html" in files and "pr/7/head.txt" in files
    assert not any(f.startswith("pr/3/") or f.startswith("pr/5/") for f in files)  # not open: swept
    assert "pr/12/head.txt" in files and "pr/x/head.txt" in files  # open, and not a number: left alone
    index = index_of(origin)
    assert "PR #7</a> 0123456" in index and "PR #12</a> bbbbbbb" in index
    assert "PR #3" not in index and "script" not in index and "ccccccc" not in index


@needs_bash
def test_publish_without_a_page_removes_the_older_folder(tmp_path):
    origin = make_pages(tmp_path, {"7": "aaaaaaa", "12": "bbbbbbb"})
    artifact_tree(tmp_path, {"comment.md": GOOD_COMMENT})
    env = {"PR": "7", "HEAD_SHA": SHA, "PAGE": "false", "GH_TOKEN": "t"}
    assert run_step("publish", "Update gh-pages", tmp_path, env, gh=OPEN_PRS).returncode == 0
    files = published(origin)
    assert not any(f.startswith("pr/7/") for f in files) and "pr/12/head.txt" in files


@needs_bash
def test_publish_deletes_nothing_when_the_open_list_cannot_be_read(tmp_path):
    origin = make_pages(tmp_path, EXISTING)
    before = published(origin)
    artifact_tree(tmp_path, {"comment.md": GOOD_COMMENT, "index.html": b"<html>new"})
    env = {"PR": "7", "HEAD_SHA": SHA, "PAGE": "true", "GH_TOKEN": "t"}
    result = run_step("publish", "Update gh-pages", tmp_path, env, gh="exit 1\n")
    assert result.returncode != 0
    assert published(origin) == before
    assert (tmp_path / "pages" / "pr" / "3" / "head.txt").exists()


@needs_bash
def test_cleanup_removes_its_folder_and_any_closed_one_it_missed(tmp_path):
    origin = make_pages(tmp_path, {"3": "aaaaaaa", "9": "bbbbbbb", "12": "ccccccc"})
    result = run_step("cleanup", "Remove pr/<n>/ and rebuild the root index", tmp_path,
                      {"PR": "3", "GH_TOKEN": "t"}, gh="echo 12\n")
    assert result.returncode == 0, result.stderr
    files = published(origin)
    assert [f for f in files if f.startswith("pr/")] == ["pr/12/head.txt", "pr/12/index.html"]
    assert "PR #12</a> ccccccc" in index_of(origin) and "PR #9" not in index_of(origin)


@needs_bash
def test_cleanup_deletes_nothing_when_the_open_list_cannot_be_read(tmp_path):
    origin = make_pages(tmp_path, {"3": "aaaaaaa", "9": "bbbbbbb"})
    before = published(origin)
    result = run_step("cleanup", "Remove pr/<n>/ and rebuild the root index", tmp_path,
                      {"PR": "3", "GH_TOKEN": "t"}, gh="exit 1\n")
    assert result.returncode != 0 and published(origin) == before


def push_hook(tmp, fail_first_only):
    log = tmp.as_posix() + "/pushes.log"
    marker = tmp.as_posix() + "/failed-once"
    body = f'echo x >> "{log}"\n'
    body += f'if [ ! -f "{marker}" ]; then touch "{marker}"; exit 1; fi\n' if fail_first_only else "exit 1\n"
    hook = tmp / "pages" / ".git" / "hooks" / "pre-push"
    with open(hook, "w", newline="\n") as handle:
        handle.write("#!/bin/sh\n" + body)
    hook.chmod(0o755)
    return tmp / "pushes.log"


@needs_bash
@pytest.mark.parametrize("job, key, env", [
    ("publish", "Update gh-pages", {"PR": "7", "HEAD_SHA": SHA, "PAGE": "true", "GH_TOKEN": "t"}),
    ("cleanup", "Remove pr/<n>/ and rebuild the root index", {"PR": "3", "GH_TOKEN": "t"}),
])
def test_the_push_is_tried_three_times_at_most_without_force(tmp_path, job, key, env):
    origin = make_pages(tmp_path, {"3": "aaaaaaa"})
    artifact_tree(tmp_path, {"comment.md": GOOD_COMMENT, "index.html": b"<html>"})
    log = push_hook(tmp_path, fail_first_only=False)
    before = published(origin)
    result = run_step(job, key, tmp_path, env, gh=OPEN_PRS)
    assert result.returncode != 0
    assert len(log.read_text().split()) == 3 and published(origin) == before


@needs_bash
def test_a_push_that_fails_once_is_retried_and_succeeds(tmp_path):
    origin = make_pages(tmp_path, {"3": "aaaaaaa"})
    artifact_tree(tmp_path, {"comment.md": GOOD_COMMENT, "index.html": b"<html>"})
    log = push_hook(tmp_path, fail_first_only=True)
    env = {"PR": "7", "HEAD_SHA": SHA, "PAGE": "true", "GH_TOKEN": "t"}
    assert run_step("publish", "Update gh-pages", tmp_path, env, gh="echo 7\necho 3\n").returncode == 0
    assert len(log.read_text().split()) == 2 and "pr/7/index.html" in published(origin)


CAPTURE = ('for a in "$@"; do case "$a" in body=@*) cat "${a#body=@}" > captured.md;; esac; done\n'
           'echo "$*" >> calls.log\n'
           'case "$*" in *--paginate*) echo "${EXISTING_COMMENT}";; esac\n')


@needs_bash
def test_a_failed_build_posts_a_constant_comment_and_touches_no_page(tmp_path):
    env = {"BUILD": "failure", "PR": "7", "GH_TOKEN": "t", "SERVER_URL": "https://github.com",
           "RUN_ID": "123456", "EXISTING_COMMENT": ""}
    assert run_step("publish", "Post or update the comment", tmp_path, env, gh=CAPTURE).returncode == 0
    assert (tmp_path / "captured.md").read_text() == (
        "<!-- erd-preview -->\nNo ERD preview: the preview build failed; "
        "see the workflow run https://github.com/o/r/actions/runs/123456\n")
    assert "pages" not in (tmp_path / "calls.log").read_text()


@needs_bash
@pytest.mark.parametrize("run_id, server", [("12; rm -rf /", "https://github.com"), ("1", "http://evil"),
                                            ("1", "https://x/$(id)")])
def test_a_failed_build_comment_refuses_odd_run_values(tmp_path, run_id, server):
    env = {"BUILD": "failure", "PR": "7", "GH_TOKEN": "t", "SERVER_URL": server, "RUN_ID": run_id,
           "EXISTING_COMMENT": ""}
    assert run_step("publish", "Post or update the comment", tmp_path, env, gh=CAPTURE).returncode != 0


@needs_bash
def test_a_good_build_posts_the_builds_comment_and_patches_an_existing_one(tmp_path):
    artifact_tree(tmp_path, {"comment.md": GOOD_COMMENT})
    env = {"BUILD": "success", "PR": "7", "GH_TOKEN": "t", "SERVER_URL": "https://github.com",
           "RUN_ID": "1", "EXISTING_COMMENT": "99"}
    assert run_step("publish", "Post or update the comment", tmp_path, env, gh=CAPTURE).returncode == 0
    assert (tmp_path / "captured.md").read_bytes() == GOOD_COMMENT
    assert "-X PATCH repos/o/r/issues/comments/99" in (tmp_path / "calls.log").read_text()


def test_the_build_url_comes_from_the_repository_with_a_lowercase_owner():
    script = step_of(preview_jobs()["build"], "Build the page and the comment")["run"]
    assert "rdaudt-dm-poc" not in script
    assert '--url "https://$owner.github.io/$repo/pr/$PR/"' in script
    assert "tr 'A-Z' 'a-z'" in script and "GITHUB_REPOSITORY%%/*" in script


# ---- the DA list comes from config/project.yaml on main, not from the workflow files ----
NOTIFY = ("notify-pr.yml", "notify-review.yml")


@pytest.mark.parametrize("name", NOTIFY)
def test_notify_workflows_name_no_login_and_no_app_id(name):
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    assert "rdaudt" not in text.lower()
    assert "5986108" not in text


@pytest.mark.parametrize("name", NOTIFY)
def test_notify_jobs_read_the_da_list_from_main(name):
    for job_name, job in jobs(name).items():
        if job_name in ("ai", "gate"):  # neither needs a login
            continue
        checkout = job["steps"][0]
        assert checkout["uses"].startswith("actions/checkout@")
        assert checkout["with"]["ref"] == "main" and checkout["with"]["persist-credentials"] is False
        assert "config/project.yaml" in checkout["with"]["sparse-checkout"]
        assert "scripts/da-logins.sh" in checkout["with"]["sparse-checkout"]
        da = job["steps"][1]
        assert da["id"] == "da" and "scripts/da-logins.sh" in da["run"]
        assert job["permissions"] == {"contents": "read"}
        assert "steps.da.outputs.logins" in job["steps"][2]["if"]


def test_the_ai_message_comes_only_from_this_deployments_app():
    job = jobs("notify-review.yml")["ai"]
    assert "github.event.check_run.app.slug == vars.APP_SLUG" in job["if"]


@needs_bash
def test_da_logins_prints_the_lowercase_logins_with_role_da(tmp_path):
    cfg = tmp_path / "project.yaml"
    cfg.write_bytes(b"org: x\r\nfeatures:\r\n  telegram: false\r\npeople:\r\n  Alice: da\r\n  bob: project\r\n"
                    b"  \"Carol\": da   # architect\r\n  dave: project\r\nother:\r\n  erin: da\r\n")
    script = Path(__file__).parent.parent / "scripts" / "da-logins.sh"
    done = subprocess.run([BASH, str(script), str(cfg)], capture_output=True, text=True)
    assert done.returncode == 0
    assert done.stdout.split() == ["alice", "carol"]


@needs_bash
def test_da_logins_with_no_people_prints_nothing(tmp_path):
    cfg = tmp_path / "project.yaml"
    cfg.write_text("org: x\n", encoding="utf-8")
    script = Path(__file__).parent.parent / "scripts" / "da-logins.sh"
    done = subprocess.run([BASH, str(script), str(cfg)], capture_output=True, text=True)
    assert done.returncode == 0 and done.stdout == ""


# ---- optional integrations: config/project.yaml on main says whether each one is on ----

def script_says(tmp_path, text, name="telegram"):
    cfg = tmp_path / "project.yaml"
    cfg.write_bytes(text)
    script = Path(__file__).parent.parent / "scripts" / "integration-enabled.sh"
    done = subprocess.run([BASH, str(script), name, str(cfg)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@needs_bash
def test_integration_is_on_only_when_enabled_is_true(tmp_path):
    on = b"org: x\nintegrations:\n  telegram:\n    enabled: true   # demo\npeople:\n  a: da\n"
    assert script_says(tmp_path, on) == "true"
    assert script_says(tmp_path, on.replace(b"\n", b"\r\n")) == "true"
    assert script_says(tmp_path, on, name="jira") == "false"


@needs_bash
@pytest.mark.parametrize("text", [
    b"org: x\n",
    b"integrations:\n",
    b"integrations:\n  telegram:\n    enabled: false\n",
    b"integrations:\n  telegram:\n    enabled: \"true\"\n",
    b"integrations:\n  telegram:\n    enabled: truthy\n",
    b"integrations:\n  telegram:\n    other: true\n",
    b"integrations:\n  telegram: {enabled: true}\n",
    b"integrations:\n  jira:\n    enabled: true\n  telegram:\n    enabled: false\n",
    b"features:\n  telegram: true\n",
    b"other:\n  telegram:\n    enabled: true\n",
])
def test_everything_but_a_literal_true_is_off(tmp_path, text):
    assert script_says(tmp_path, text) == "false"


@needs_bash
def test_a_missing_file_is_off(tmp_path):
    script = Path(__file__).parent.parent / "scripts" / "integration-enabled.sh"
    done = subprocess.run([BASH, str(script), "telegram", str(tmp_path / "none.yaml")], capture_output=True, text=True)
    assert done.returncode == 0 and done.stdout.strip() == "false"


@needs_bash
def test_the_deployments_own_file_turns_telegram_on():
    root = Path(__file__).parent.parent
    done = subprocess.run([BASH, str(root / "scripts" / "integration-enabled.sh"), "telegram", str(root / "config" / "project.yaml")],
                          capture_output=True, text=True)
    assert done.stdout.strip() == "true"


@pytest.mark.parametrize("name", NOTIFY)
def test_every_telegram_workflow_has_a_gate_and_every_send_job_needs_it(name):
    all_jobs = jobs(name)
    gate = all_jobs["gate"]
    assert gate["permissions"] == {"contents": "read"}
    checkout = gate["steps"][0]
    assert checkout["with"]["ref"] == "main" and checkout["with"]["persist-credentials"] is False
    assert "scripts/integration-enabled.sh" in checkout["with"]["sparse-checkout"]
    flag = gate["steps"][1]
    assert flag["id"] == "flag" and "integration-enabled.sh telegram" in flag["run"]
    assert gate["outputs"]["enabled"] == "${{ steps.flag.outputs.enabled }}"
    for job_name, job in all_jobs.items():
        if job_name == "gate":
            continue
        assert job["needs"] == "gate", job_name
        assert "needs.gate.outputs.enabled == 'true'" in job["if"], job_name


@pytest.mark.parametrize("name", NOTIFY)
def test_only_the_gate_looks_at_the_token_and_it_never_prints_it(name):
    gate_step = jobs(name)["gate"]["steps"][1]
    assert "echo \"$TOKEN" not in gate_step["run"] and "echo $TOKEN" not in gate_step["run"]
    assert "::warning::" in gate_step["run"]


# The duplicate search installs a large set of third-party libraries. They must never
# share a machine with the model key.
def test_the_search_libraries_are_installed_in_a_job_without_secrets():
    for path in WORKFLOWS.glob("*.yml"):
        for name, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items():
            if "requirements-similar.txt" in yaml.safe_dump(job, width=10000):
                assert (path.name, name) == ("review.yml", "prepare")
    job = jobs("review.yml")["prepare"]
    text = yaml.safe_dump(job, width=10000)
    assert "secrets." not in text and "environment" not in job
    assert job["permissions"] == {"contents": "read"}
    install = next(s for s in job["steps"] if "requirements-similar.txt" in s.get("run", ""))
    assert "download.pytorch.org/whl/cpu" in install["run"]
    assert "[ -f .app/requirements-similar.txt ]" in install["run"]  # safe before app.pin moves


def test_the_model_job_gets_the_prepared_files_and_nothing_else_from_that_job():
    prepare, ai = jobs("review.yml")["prepare"], jobs("review.yml")["ai"]
    upload = next(s for s in prepare["steps"] if s.get("uses", "").startswith("actions/upload-artifact@"))
    download = next(s for s in ai["steps"] if s.get("uses", "").startswith("actions/download-artifact@"))
    # The whole folder: the candidate list the answer is checked against travels with the prompt.
    assert upload["with"]["path"] == download["with"]["path"] == "${{ runner.temp }}/review"
    assert upload["with"]["name"] == download["with"]["name"]
    assert upload["with"]["overwrite"] is True  # a re-run of the job uploads again
    assert ai["needs"] == "prepare"
    assert prepare["outputs"]["status"] == "${{ steps.prepare.outputs.status }}"
    for step in (download, next(s for s in ai["steps"] if s.get("id") == "call")):
        assert step["if"] == "needs.prepare.outputs.status == 'review'"
    assert not any("actions/cache@" in s.get("uses", "") for s in ai["steps"])


@pytest.mark.parametrize("name", ["bootstrap.sh", "bootstrap.ps1"])
def test_bootstrap_installs_the_search_libraries_when_the_app_has_them(name):
    text = (WORKFLOWS.parent.parent / "scripts" / name).read_text(encoding="utf-8")
    assert "requirements-similar.txt" in text and "download.pytorch.org/whl/cpu" in text
