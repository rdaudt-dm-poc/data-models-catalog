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
