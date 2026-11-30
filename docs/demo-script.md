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

    git clone https://roquedaudt@github.com/rdaudt-dm-poc/data-models-catalog.git D:\projects\dmc-team
    git -C D:\projects\data-models-catalog remote set-url origin https://rdaudt@github.com/rdaudt-dm-poc/data-models-catalog.git

Sign in as the account named in the URL when Git asks. After the first project
team push, check on the repository's **Activity** page that `roquedaudt` pushed it.

## How to start a scenario

Each scenario copies a prepared `seed/` branch onto the current `main`. Replace
`s01` and use a new run number each time.

    git fetch origin
    git switch -c demo/run1-s01 origin/main
    git cherry-pick origin/seed/s01
    git push -u origin HEAD

Then open a **draft** pull request:

- Project team: in the `roquedaudt` window, open
  `https://github.com/rdaudt-dm-poc/data-models-catalog/compare/main...demo/run1-s01?expand=1`
  and choose **Create draft pull request**.
- DA: `gh pr create --draft --base main --title "..." --body "..."`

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

For limited time: 2 (real view impact), 3 (breaking drop) and 5 (solo override).
Open the pull requests for 2 and 3 beforehand so nobody waits for checks.

## Project team changes

### 1. Clean additive change

Clone: project team. Seed: `s01`.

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

1. As `roquedaudt`, open an issue: title `We need the invoice date in internet
   sales`, body saying what, why and by when. (There is no issue template yet.)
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
open, and delete the `demo/` branches. Keep the `seed/` branches.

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
