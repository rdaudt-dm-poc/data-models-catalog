# Data modeling standards (DM-STD-01 v1.0)

Generated from `rules.yaml` by `python -m tools.rules_md`. Do not edit by hand.

Checks report only violations that a pull request introduces.

| ID | Rule | Severity | Checked by |
|---|---|---|---|
| N-01 | Table names are PascalCase singular nouns. | blocking | validator |
| N-02 | Column names are PascalCase, letters and digits only. | blocking | validator |
| N-03 | A table's single-column primary key is named &lt;TableName>ID; a Header suffix is dropped (SalesOrderHeader → SalesOrderID). | blocking | validator |
| N-04 | Foreign key columns match the referenced key's name, optionally with a role prefix. | blocking | validator and AI reviewer |
| N-05 | Abbreviations only from the approved list; no reserved words. | blocking | validator |
| N-06 | Logical names are business terms in Title Case, with no abbreviations. | advisory | AI reviewer |
| D-01 | Every object and attribute has a logical description. | blocking | validator |
| D-02 | A description says what a row or value means, not a restatement of the name. | advisory | AI reviewer |
| K-01 | Every table has a primary key. | blocking | validator |
| K-02 | Relationships declare cardinality; their columns exist with matching types. | blocking | validator |
| T-01 | No deprecated types (text, ntext, image). | blocking | validator |
| T-02 | Yes/no attributes use bit and end in Flag. | advisory | validator and AI reviewer |
| C-01 | Attributes holding personal information are classified pii. | blocking | validator and AI reviewer |
| I-01 | Breaking changes (drop, rename, type narrowing, nullability tightening) with downstream consumers carry a justification in the PR. | blocking | validator and AI reviewer |
| I-02 | Views that depend on a changed column are updated in the same PR, or listed as accepted breakage. | blocking | AI reviewer |
