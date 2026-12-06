# data-models-catalog

Proof of concept: data models as code. Anyone on a project team can draft a model
change, automated checks and an AI review advise, and a data architect decides.

This repository holds the models and the workflow that governs them. The tools,
rules and assistant guidance are in
[data-models-catalog-app](https://github.com/rdaudt-dm-poc/data-models-catalog-app),
which this repository runs at the exact commit `app.pin` names. Only changes here
go through data architect review; the app is maintained like ordinary software.

## Drafting a change with the assistant

You need git, Python 3.12, the GitHub CLI (`gh auth login`) and Claude Code.
Clone this repository, run `scripts/bootstrap` (`.ps1` on Windows, `.sh` elsewhere),
then run `claude` here and describe what you need, for example "we need to record
which promotion code a customer used on an order". It asks what it needs, edits
the model files, shows the impact and opens a draft pull request after you confirm.

## What is here

| Path | Content |
|---|---|
| `models/<Database>/<Schema>/<Object>.yaml` | One file per table or view: 91 from AdventureWorks2019, 35 from AdventureWorksDW2019 |
| `app.pin` | The app commit the checks run. Moving it changes what is enforced, so a DA approves it; a comment says what changes |
| `.github/workflows/` | The checks, the AI review, routing, the decision log and the pin review |
| `.github/rulesets/`, `CODEOWNERS` | Who must approve what |
| `scripts/bootstrap.*` | Sets up a clone for the assistant |
| `CLAUDE.md` | Short guidance; the rest is loaded from the app |

Decisions are recorded with a `/decision` comment on a pull request; see the app
repository's documentation for the format and the demo.

| Team | Role |
|---|---|
| `data-architects` | Owns everything, approves changes |
| `project-teams` | Drafts changes through pull requests |
