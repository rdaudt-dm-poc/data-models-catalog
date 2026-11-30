# data-models-catalog

Proof of concept: data models as code. Anyone on a project team can draft a model
change, automated checks and an AI review advise, and a data architect decides.

Status: models and lineage are loaded from the AdventureWorks sample databases.
`model-schema`, `standards` and `ai-review` are real. The AI advises; a data architect decides.

## What is here

| Path | Content |
|---|---|
| `models/<Database>/<Schema>/<Object>.yaml` | One file per table or view: 91 from AdventureWorks2019, 35 from AdventureWorksDW2019 |
| `standards/RULES.md` | The 15 modeling standards (source: `rules.yaml`). Only violations a change introduces are reported |
| `tools/impact.py` | Posts an impact report on each pull request: what is downstream of the change, with a diagram |
| `.claude/skills/model-review/` | The AI review procedure, used by CI and locally |
| `schema/model.schema.json` | The structure every model file must pass |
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
