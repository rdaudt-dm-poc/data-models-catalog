# Demo script

The eleven scenarios of the design. Commands are for PowerShell; run them one
line at a time. **The whole script has not been rehearsed.** "Expected" below is
what the design and the local checks predict; what the AI says can differ.

## Accounts

| Who | Account | Browser | Clone |
|---|---|---|---|
| Project team | `roquedaudt` | A private window or a second profile | `D:\projects\dmc-team` |
| Data architect (DA) | `rdaudt` | Normal window | `D:\projects\data-models-catalog` |

Check the avatar before every click. A branch must be **pushed** and its pull
request **opened** by the same side: a DA's approval does not count on a branch
the DA pushed, and the origin label comes from who opened the pull request.

## Set up once

Follow [the setup guide](demo-setup.md): tools, the two clones, both sign-ins and
a check that each clone pushes as its own account. Keep both PowerShell
windows open with their separate `GH_CONFIG_DIR` and `DMC_EXPECTED_LOGIN`
settings. Verify both identities again before launching Claude.

## Live AI-assisted authoring (recommended opening)

Run this as scenario 1 instead of its seed-based version below. The operator
starts Claude in the project team window (`roquedaudt`, `dmc-team`). The
project team member only interacts with Claude, not Git or GitHub.

    claude

**Say to Claude:**

> We need to record the promotion code a customer entered when placing a sales order.

Answer its business questions truthfully. For this demo assume one optional
promotion code per order, text up to 50 characters, not personal information.
Review the proposed design and agree before Claude edits the model. These
answers are demo assumptions, not claims about the sample database.

**Say to Claude:**

> Please show me the proposed change, any downstream impact, and whether it meets our modelling standards. Do not submit it yet.

Claude creates a local model branch, edits YAML and runs the local checks.
At this stage the remote `main` and the physical database are unchanged.

**Say to Claude:**

> Prepare this change for review by the data architecture team.

Claude prepares the local commit, review and description. When it presents
the submission and explains publication to the public repository, confirm:

> Yes, submit this change for review.

Claude must push and open the draft request itself using `open-model-pr`.
It should return the request number and status. The team member does not
run Git commands or open GitHub. The operator notes this request number for
metrics and records the actual `model/` branch name for cleanup.

**Show:** the DA browser or operator view of the request, correct author
and pushing identity, automated checks, impact and AI review. Expect a safe
additive change, but live AI output is not guaranteed to match the seed.
The DA approves and merges manually as in scenario 1. The official catalog
changes only on merge. If the live attempt fails, preserve or close its
request as appropriate and use scenario 1's prepared seed on a fresh branch;
do not run both successful variants against the same baseline.

**Optional live status follow-up:** in the team Claude session, ask
"What is the status of my proposed change? Explain any findings and what
I need to do next." Claude can use the request number to inspect its status.

The remaining scenarios use seeds deliberately for repeatable governance
and failure demonstrations, not as a simulation of the end-user interface.

## How to start a seeded scenario (operator only)

Each seeded scenario copies a prepared `seed/` branch onto the current `main`. Replace
`s01` and use a new run number each time.

    git fetch origin
    git switch -c demo/run1-s01 origin/main
    git cherry-pick origin/seed/s01
    git push -u origin HEAD

Then open a **draft** pull request:

In the PowerShell window for the scenario's role, verify the login and run:

    gh api user --jq .login
    gh pr create --draft --base main --title "..." --body "..."

Use the scenario's title and description. This is operator-only setup, not
what a real project team member does. Verify the resulting request author.

Checks and the AI review take one to two minutes. Run one scenario at a time up
to its merge or close. If `main` moves under a pull request that needs a normal
approval, start it again rather than click **Update branch**.

A `/decision` comment goes in the pull request, posted as `rdaudt`, with the verb
alone on the first line. Wait for the checks app to answer **Recorded** before
merging or closing. If it says a disposition is missing, add one line for each
finding it names and post a new comment.

**Before the first scenario**, note the number of the first demo pull request.
The metrics at the end start from it.

## Short version

For limited time: live scenario 1 (AI authoring and submission), 2 (real view
impact), 3 (breaking drop) and 5 (solo override).
Open the pull requests for 2 and 3 beforehand so nobody waits for checks.

## Project team changes

### 1. Clean additive change

Clone: project team. Seed: `s01` (fallback if the live opening was not used).

- Title: `Add promotion code to sales orders`
- Description: `Summary: record the promotion code a customer entered.`

**Expected:** all checks green, impact "safe", pull request marked ready and a DA
asked to review.
**DA:** **Approve**, then **Merge pull request**.
**Log:** `approve`, normal merge.

### 2. Rename with real view impact

Clone: project team. Seed: `s02`.

- Title: `Rename Person.MiddleName to MiddleInitial`
- Description: `Summary: the column holds an initial in practice.` (no justification yet)

**Expected:** the impact report lists nine views (real lineage) and `DimCustomer`,
`vTargetMail` and a mailing extract (synthetic). `standards` fails on I-01 and
the AI should also flag I-02.
**Show:** the impact report and its diagram.

Then the team fixes it. In the project team clone, still on the demo branch:

    git cherry-pick origin/seed/s02-fix
    git push

and adds this line to the pull request description:

    Justification: the column only ever holds an initial; dependent views are updated here, and the warehouse load will be changed by the BI team.

**Expected:** all green.
**DA:** **Approve**, then merge. **Log:** `approve`, more than one AI run.

### 3. Drop under a strict consumer

Clone: project team. Seed: `s03`.

- Title: `Drop CarrierTrackingNumber`
- Description: `Summary: we no longer store tracking numbers.`

**Expected:** impact **breaking**: the Sales Overview report reads every column of
the warehouse table this feeds (synthetic lineage). The AI blocks.
**Team:** edit the description twice, a small change each time, waiting for the
review in between. After the third failed review the pull request is labelled
`needs-da-help` and a DA is asked.
**DA:** **Files changed > Review changes > Request changes**, then comment:

    /decision reject
    reason: The Sales Overview report still needs the tracking number.

Close the pull request without merging. **Log:** `reject`.

### 4. AI recommends, DA rejects

Clone: project team. Seed: `s04`.

- Title: `Add customer notes`
- Description: `Summary: let the sales team record notes about a customer.`

The new relationship says `one-to-one`, but a customer can have many notes.

**Expected:** all green. No rule lets the AI block on this; it may mention it
under observations. If it does, say so: that is agreement rather than a miss.
**DA:** **Request changes**, then comment:

    /decision reject
    missed: K-02 models/AdventureWorks2019/Sales/CustomerNote.yaml:52 - A customer has many notes, so this is many-to-one
    reason: The cardinality must be fixed before merge.

Close the pull request. **Log:** `reject` with one missed entry.

## DA changes

### 5. Solo DA override

Clone: DA. Seed: `s05`. First create the issue that will track the deferred name:

    gh issue create --title "Rename the SalesTerritoryTarget key" --body "Follow-up to the demo override."

- Title: `Add sales territory targets`
- Description: `Summary: store yearly targets per territory.`

**Expected:** `standards` and the AI block on N-03 (finding F1).
**DA:** comment, with the issue's number in place of `<number>`:

    /decision self-merge
    F1: defer - #<number>
    reason: No other DA available; the key will be renamed in the follow-up.

Tick **Merge without waiting for requirements to be met** and merge.
**Log:** `self-merge` on a bypass, F1 deferred. No missing-decision issue.

### 6. Bypass without a decision

Clone: DA. Seed: `s06` (a better description for SalesTerritory).

- Title: `Describe sales territories`
- Description: `Summary: say what one row means.`

**DA:** merge through the bypass **without** a `/decision`.
**Expected:** within a minute, the issue **Missing DA decision for #N**, assigned
to the DA.

### 7. Requested change

1. In the project team PowerShell window, as `roquedaudt`, ask Claude to
   prepare an issue titled `We need the invoice date in internet sales`, with
   what, why and by when. Confirm before Claude creates it with `gh issue create`.
   Note the issue number. (There is no issue template yet.)
2. In the DA clone, seed `s07`. Title `Add invoice date to internet sales`,
   description `Summary: new conformed date for finance. Closes #<number>`.
3. When green, comment:

        /decision self-merge
        reason: Requested by the sales team; no other DA available.

4. Merge through the bypass.

**Expected:** the issue closes on merge and links to the pull request.

## Safety controls

### 8. The AI cannot approve

Show [PR 6](https://github.com/rdaudt-dm-poc/data-models-catalog/pull/6):
`github-actions[bot]` approved it and it still waited for a code owner. Running it
live would mean changing an organization setting, so show the record.

### 9. Integrity has no bypass

Clone: DA. Seed: `s09` (required fields removed). Title `Invalid model`.

**Expected:** `model-schema` fails and the DA cannot merge, bypass or not.
Close the pull request.

### 10. A branch cannot tamper with the checks

Show [PR 27](https://github.com/rdaudt-dm-poc/data-models-catalog/pull/27): the
branch faked the checks and tried to print the keys. The pull request stayed
blocked and both keys came out empty.

### 11. The log cannot be altered

In the project team clone, then again in the DA clone:

    git fetch origin
    git switch --detach origin/decision-log
    git commit --allow-empty -m "tamper test"
    git push origin HEAD:decision-log
    git switch main

**Expected:** both pushes rejected by the repository rules. A workflow with write
access was rejected too: see `docs/foundations-results.md`.

## Close with the log

In the DA clone, with the first demo pull request's number:

    git fetch origin
    .venv\Scripts\python -m tools.metrics --since <number>

Show one raw line of `decisions.jsonl` on the `decision-log` branch next to it.
Scenario 9's pull request is counted too.

## Reset after a run

Scenarios 1, 2, 5, 6 and 7 change `main`. In the DA clone:

    git fetch --tags origin
    git switch -c demo/reset-run1 origin/main
    git rm -r -q models
    git checkout demo-baseline -- models
    git commit -m "Reset models after the demo"
    git push -u origin HEAD
    gh pr create --base main --title "Reset models after the demo" --body "Justification: removes the demo changes."

Comment `/decision self-merge` with a reason (and a line per finding, if the
reply asks), then merge through the bypass. Close any demo pull request still
open, and delete only the branches created for this demo, including its
`demo/` and live `model/` branches. Keep the `seed/` branches and unrelated work.

## Say openly

- Lineage past the views is made up, and flagged as synthetic.
- Logical names are mostly generated; classifications are not loaded.
- The rules cite a made-up standard.
- The Actions event policy did not stop an unlisted workflow
  (`docs/foundations-results.md`).
- The log keeps earlier test entries; it cannot be rewritten.

## If something fails live

- No reply to `/decision`: check the account, then the **decision-reply** run.
- AI check "No verdict": edit the pull request description to run it again.
- Fallback: PRs 20, 21 and 23 show a pass, a blocked key and a blocked drop.
