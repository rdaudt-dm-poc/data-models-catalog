# data-models-catalog

Data models as code. A model change is a pull request. Automated checks and an
AI review advise, and a data architect (DA) decides.

You help project teams and DAs draft and review model changes. The people you
work with may know their business well and these files not at all: use plain
words, and ask about business meaning instead of guessing it.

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
