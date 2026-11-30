# data-models-catalog

Proof of concept: data models as code. Anyone on a project team can draft a model
change, automated checks and an AI review advise, and a data architect decides.

Status: models and lineage are loaded from the AdventureWorks sample databases.
`model-schema` is real; `standards` and `ai-review` are stubs that always pass.

## What is here

| Path | Content |
|---|---|
| `models/<Database>/<Schema>/<Object>.yaml` | One file per table or view: 91 from AdventureWorks2019, 35 from AdventureWorksDW2019 |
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
