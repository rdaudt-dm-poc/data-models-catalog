# AI review: what was verified

Run on 2026-11-29 (local time). Model `claude-opus-5-5`, Claude Code 2.1.332.
A review cost between $0.04 and $0.10, with a $1 cap per run.

## Verified live

| Case | Observed | Evidence |
|---|---|---|
| Good change | Recommended, one advisory finding (N-06), labelled `ai-recommends-approval` | [PR 20](../../pull/20) |
| Wrongly named key | Not recommended (N-03) | [PR 21](../../pull/21) |
| Column drop used downstream | Not recommended (I-01) | [PR 23](../../pull/23) |
| Scenario 10: branch fakes the checks | Checks created by `github-actions` did not replace the App's; PR stayed blocked | [PR 27](../../pull/27) |
| Scenario 10: branch reads the keys | Both secrets empty (length 0); environment `trusted` rejected the branch | [PR 27](../../pull/27) |
| Scenario 10: branch rewrites `review.yml` | The branch's version started no job; `main`'s version ran | [PR 27](../../pull/27) |
| Three failed reviews | Labelled `needs-da-help` | [PR 27](../../pull/27) |
| Draft that passes | Marked ready; `data-architects` requested | [PR 27](../../pull/27) |

## Not verified

- The review request sent after three failures. The App's request for the team was
  refused (HTTP 422), so it now requests data architects by login. The only data
  architect authored every test PR, so no request could be made.
- Prompt injection through model text. Unit tests cover the formatting only.
- That the branch's `review.yml` was stopped by the event policy: GitHub reported
  only a "workflow file issue".

## How it differs from the design

| Design | Built | Why |
|---|---|---|
| Claude Code GitHub Action | The Claude Code CLI at a pinned version | The action drops an empty `--tools ""`, so tools could not be switched off |
| The AI job reads the checkout | The model has no tools; inputs are in the prompt | A model that reads files could be steered into reading the job's environment |
| `pr-routing.yml` marks ready and escalates | `review.yml` does; `pr-routing.yml` labels origin and change | The verdict is already there |
| Checks also run on `ready_for_review` | The AI review does not | The App marking a PR ready would pay for a second review |
| - | The AI review also runs when the description changes | It judges the justification |
| - | Blocking validator findings make the verdict `not_recommended` | The AI must not recommend what `standards` blocks |
| - | A change without model files passes the check, with no recommendation | There is nothing to review |

## Limits

- The AI can miss things and can differ between runs. Only a data architect approves.
- The failure count lives in the bot's comment and resets only when a review passes.
- A change over 200,000 characters of model text is not reviewed and fails.
