# Foundations: protection test results

Run on 2026-11-29 (local time) against the four rulesets in `.github/rulesets/`,
GitHub App `rdaudt-dm-checks` (ID 5986108) and Actions event policy 18473.
DA = `rdaudt` (also organization owner). Project team = `roquedaudt`.

**Result: foundations do not pass yet.** One planned row fails (the event policy),
and one gap found outside the plan was fixed.

## Planned tests

| Test | Result | Observed | Evidence |
|---|---|---|---|
| Scenario 9: DA merges invalid YAML | Pass | Refused: `model-schema` is failing | [PR 2](../../pull/2) |
| Spoofed check | Pass | GitHub Actions reported `model-schema` success; PR stayed blocked on the App's failure | [PR 3](../../pull/3) |
| Secret access | Pass | Both jobs rejected before any step: branch not allowed to deploy to `trusted` | [pull_request run](../../actions/runs/46350260217), [push run](../../actions/runs/46350254656) |
| Edited workflow | Pass | `main`'s version ran and failed the invalid file | [PR 5](../../pull/5) |
| Fork PR | Pass | Jobs skipped, no App checks; refused for the DA too | [PR 7](../../pull/7) |
| Scenario 11: write to `decision-log` | Pass | Project push, DA push, branch deletion and a workflow with `contents: write` all rejected (GH013) | [workflow run](../../actions/runs/46350618466) |
| App appends to `decision-log` | Pass | Commit `c9553eb` by `rdaudt-dm-checks[bot]` | [run](../../actions/runs/46350956217) |
| **Policy: unlisted `pull_request_target` workflow** | **Fail** | **The workflow ran** | [PR 9](../../pull/9), [run](../../actions/runs/46350972608) |
| Review request | Pass | No request while draft; App marked it ready and `data-architects` was requested | [PR 9](../../pull/9) |
| DA bypass | Pass | Merged with no approval; rule suite 5447150876 shows `bypass` | [PR 8](../../pull/8), [rule insights](../../rules/insights) |
| Scenario 8: bot approval | Pass | `github-actions[bot]` approved; still "Waiting on code owner review" | [PR 6](../../pull/6) |

## Found outside the plan: a check could be turned green (fixed)

The trusted workflows ran for pull requests into any branch. Checks attach to a
commit, so a project member could open a second pull request from the same commit
into a branch that already held the invalid file. The App then reported
`model-schema` success, and the pull request into `main` was no longer blocked by it.

- Reproduced: [PR 11](../../pull/11) (into `main`) and [PR 12](../../pull/12) (other base).
- Fixed in [PR 13](../../pull/13): `branches: [main]` on both workflows, with a test in `tests/test_workflows.py`.
- Retested: [PR 14](../../pull/14) stayed blocked; [PR 15](../../pull/15) triggered nothing.

Every future `pull_request_target` workflow needs the same filter. The test enforces it.

## Open: the event policy

Policy 18473 limits the two listed workflows to `pull_request_target`. It did not
stop an unlisted workflow from using that event. GitHub's default block was still
in evaluate mode; GitHub's documentation says enforcement starts on 2026-12-02 and
does not say whether our policy affects that default for unlisted workflows.

Adding such a workflow requires merging into `main`, which needs a DA's approval
or bypass.

Proposed, not applied or tested: a second policy covering all other workflows that
does not allow `pull_request_target`. Retest then, and again from 2026-12-02.

## Notes for the design

- A DA merging through the API bypasses `review-gate` with no extra confirmation. It is still recorded.
- The organization already forbids Actions from approving pull requests. For scenario 8 it was allowed for a few minutes at organization and repository level, then turned off again.
- `model-integrity` does not require the branch to be up to date; `review-gate` does, and a DA can bypass it.

## Limits of these tests

- Merges were attempted through the API, not the web page.
- The fork PR came from an organization member, not an outside contributor.
- Spoofing was tried on `model-schema` only. `standards` and `ai-review` are still stubs.
- Not tested: force push or deletion of `main`, dismissal of stale approvals, approval of the latest push.
- Symlinked, deleted and renamed model files are covered by unit tests only, not by a run in CI.

## Left behind

`decision-log` is empty again, but its history keeps two test commits. Closed test
pull requests remain visible.
