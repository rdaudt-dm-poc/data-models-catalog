# Decisions: results

Build step "Decisions" (design sections 10 and 11), 2026-11-29. `/decision`
comments, the decision log, the missing-decision issue, `tools/metrics.py` and
the `da-decision` skill: PRs 31 and 34.

## Verified live

| What | Result | Evidence |
|---|---|---|
| Bypass merge with no decision | Logged; issue opened and assigned to the DA | PR 31, issue 32 |
| AI comment carries verdict, finding IDs and run count | Yes | PR 33 |
| `/decision` naming a finding that does not exist | "Not recorded", with the reason | PR 33 |
| Valid `/decision reject` with a `missed:` line | "Recorded" by the checks app | PR 33 |
| Close without merging | Logged as `reject`, with verdict, change class and the missed rule | PR 33 |
| `tools.metrics` on the real log | Counts PR 33; `--since 34` leaves it out | |
| `/decision` from an account that is not a DA | "Not recorded" | PR 36 |
| `/decision self-merge` before a bypass merge | Logged with the reason; no issue | PR 36 |

## What went wrong

- **Replies did not run at first.** The Actions event policy lets the files it
  lists run on `pull_request_target` only, and `decisions.yml` also had
  `issue_comment`, so those runs ended in `startup_failure`. The reply job is now
  in `decision-reply.yml`, which the policy does not list. The policy was not
  changed. A test rejects any other trigger beside `pull_request_target`.
- **A decision typed on one line does not count.** On PR 34,
  `/decision self-merge reason: ...` arrived as one line, so the merge was logged
  without a decision and issue 35 opened. The verb must be alone on the first line.

## Not verified live

Covered by unit tests only:

- An override with a disposition per finding (scenario 5).
- A normal merge after a DA approval, and a "Request changes" review.
- A decision made stale by a new review.
- A comment edited by someone other than its author.
- Two log entries written at the same moment.

The `da-decision` skill has not been run in a session.

## Choices where the design said nothing

- A decision applies to the AI findings it was written against. If a later review
  changes them, it has to be posted again.
- Only `approve-with-exceptions` and `self-merge` explain a bypass merge, each
  with a disposition for every finding.
- A rejection, and what it says the AI missed or misread, stays in the log even
  if the pull request is later fixed and merged.
- A comment last edited by someone other than its author is ignored, because
  anyone with write access can edit it.
- The AI comment carries a hidden data line, so nothing is read from its prose.
  Reviews posted before this (PRs 20, 21, 23) must run again before their
  findings can be cited: edit the description.

## Limits

- A closed pull request takes no more decisions. A missing-decision issue is
  answered on the issue, and the log line keeps no reason.
- Tool and documentation PRs merged through the bypass open the issue too.
- The log cannot be rewritten, so test entries stay in it (PRs 31, 33, 34).
