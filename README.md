# data-models-catalog

Proof of concept: data models as code. Anyone on a project team can draft a model
change, automated checks and an AI review advise, and a data architect decides.

Status: models and lineage are loaded from the AdventureWorks sample databases.
`model-schema`, `standards` and `ai-review` are real. The AI advises; a data architect decides.

## Drafting a change with the assistant

You need git, Python 3.12, the GitHub CLI (`gh auth login`) and Claude Code.
Clone the repository, run `claude` in it, and describe what you need, for example
"we need to record which promotion code a customer used on an order". It asks
what it needs, edits the model files, shows the impact and opens a draft pull
request after you confirm.

## Recording a decision

A data architect records why a change is rejected, or merged through the bypass,
in a pull request comment. The checks app answers whether it was recorded.

    /decision approve-with-exceptions
    F1: reject - N-03 exempts legacy AdventureWorks names
    F2: defer - #41
    reason: Only DA available this week.

Decisions are `approve`, `approve-with-exceptions`, `reject` and `self-merge`.
A rejection can add `missed: <rule> <file>:<line> - <what>` and
`misread: F2 - <what>`. Every merged or closed pull request adds a line to
`decisions.jsonl` on the `decision-log` branch, and a bypass merge nobody
explained opens an issue. To see what the log says about the AI review:

    git fetch origin && python -m tools.metrics

## What is here

| Path | Content |
|---|---|
| `models/<Database>/<Schema>/<Object>.yaml` | One file per table or view: 91 from AdventureWorks2019, 35 from AdventureWorksDW2019 |
| `standards/RULES.md` | The 15 modeling standards (source: `rules.yaml`). Only violations a change introduces are reported |
| `tools/impact.py` | Posts an impact report on each pull request: what is downstream of the change, with a diagram |
| `CLAUDE.md`, `.claude/skills/` | Guidance for the AI modeling assistant: draft, preview impact, review, open the pull request |
| `schema/model.schema.json` | The structure every model file must pass |
| `tools/decisions.py`, `tools/metrics.py` | The `/decision` comment, the decision log and the numbers from it |
| `lineage/lineage.json` | View dependencies (real) plus ETL and report links (synthetic, flagged) |
| `tools/extract/` | `python -m tools.extract` regenerates the files from SQL Server |

## Known gaps in the content

- **Classification** is `unclassified` everywhere; the PII tags are not loaded yet.
- **Logical names** are generated from physical names, apart from a few demo objects.
- **Descriptions** come from the database. The warehouse has none.
- **Owners** and the service name `local-sqlserver` are placeholders.

| Team | Role |
|---|---|
| `data-architects` | Owns everything, approves changes |
| `project-teams` | Drafts changes through pull requests |
