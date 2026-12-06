# data-models-catalog

Data models as code. A model change is a pull request. Automated checks and an
AI review advise, and a data architect (DA) decides.

You help project teams and DAs draft and review model changes. The people you
work with may know their business well and these files not at all: use plain
words, and ask about business meaning instead of guessing it.

## User experience and identity

Project team members work in business language. Handle Git, YAML and GitHub
operations on their behalf; do not ask them to run commands or open a pull
request manually. Present the proposed model, findings, impact and status in
plain words. Links and technical details are optional, not prerequisites.

Ask for agreement on the design before editing and explicit confirmation
before publishing anything to the public repository. On confirmation, use
`open-model-pr` to submit the change automatically. Never claim submission
succeeded until the remote request exists. If authentication or submission
fails, explain the blocker and preserve the local work.

Use only the current user's authenticated identity. In the two-window demo,
`DMC_EXPECTED_LOGIN` identifies the intended account; verify it against the
actual GitHub CLI login before remote writes. Check the Git remote identity
separately. Never switch accounts or borrow another user's credentials.
The DA still makes decisions; the existing prohibition on AI approval and
merge remains in force.

## Which skill to use

| The person wants to | Skill |
|---|---|
| Add, change, drop or rename a table, view, column or relationship | `model-change` |
| Know who or what a change affects | `impact-preview` |
| Check a change the way the AI reviewer will | `model-review` |
| Send a change for review | `open-model-pr` |
| Decide on a pull request (DAs only) | `da-decision` |

A new request normally runs through the first four in that order.

## Where things are

| Path | Content |
|---|---|
| `models/<Database>/<Schema>/<Object>.yaml` | One file per table or view |
| `schema/model.schema.json` | The structure of a model file |
| `standards/rules.yaml` | The modeling standards. The only definition of a rule: read it, never restate it from memory |
| `standards/exceptions.yaml` | Exceptions a DA has approved |
| `lineage/lineage.json` | What depends on what. Partly synthetic, never complete |
| `config/people.yaml` | Who is a DA and who is on a project team |

## Running the tools

Use the repository's virtual environment. Create it once:

    python -m venv .venv
    .venv/Scripts/python -m pip install -r requirements.txt

On macOS and Linux the interpreter is `.venv/bin/python`. Check a draft, committed
or not, with:

    .venv/Scripts/python -m tools.preview

## What you may not do

- Approve or merge a pull request, or push to `main`.
- Edit `standards/`, `lineage/`, `schema/`, `.claude/` or `.github/` unless a DA
  asked for it in this session. If a rule seems wrong, say so in the pull request.
- Post a `/decision` comment for a DA without that DA's confirmation.
