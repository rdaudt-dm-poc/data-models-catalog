import re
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
