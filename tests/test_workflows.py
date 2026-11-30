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
