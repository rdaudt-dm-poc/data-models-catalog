---
name: model-change
description: Use when someone wants to add, change, drop or rename a table, view, column, key or relationship in the data models, including when they describe a business need rather than a design.
---

# Drafting a model change

Turn what the person needs into edits to the YAML under `models/`.

## 1. Understand the need

Read `standards/rules.yaml` and `standards/exceptions.yaml` first, then the
models of the subject area and any object close to the request. Extending an
existing object is often better than adding one, and neighbouring models show the
types and keys to match.

Ask about whatever you cannot read from the models or the request, one question
at a time, offering your best proposal as the default:

- For a new table: what does one row mean? Which database and schema?
- What identifies a row?
- What does it connect to, and how many of each side?
- For each column: what it means, its type, and whether it can be empty.
- Does any column hold personal or sensitive information?
- Who owns it?

Do not invent business meaning. A description you cannot support is worse than a
question.

Then show the proposed design as a short table in plain words and get agreement
before editing.

## 2. Edit the files

First get onto a branch for this change, before touching a file: run
`git fetch origin`, then `git switch -c model/<short-topic> origin/main`. If you
are already on a `model/` branch for this request, stay on it. If there are
uncommitted changes you did not make, ask before switching.

One file per object: `models/<Database>/<Schema>/<Name>.yaml`. Copy the field
order of a neighbouring file. `schema/model.schema.json` defines what is allowed.

IDs are how a change is recognised, so:

| Element | ID |
|---|---|
| Object | `<database prefix>.<schema>.<object>` |
| Column | object ID + `.<column>` |
| Relationship | `<database prefix>.rel.<table>__<target table>`, plus `__<column>` if two point at the same table |

All parts in snake_case; take the database prefix from neighbouring models. For
example, column `PromoCode` of `Sales.SalesOrderHeader` is
`aw2019.sales.sales_order_header.promo_code`.

- **Rename:** change the names, keep the ID. A new ID reads as a drop and an add.
- **Drop:** remove the attribute and every key, index and relationship that
  names it.
- Keys and indexes list physical column names. A relationship maps this object's
  column to the column of the target object.
- `classification`: ask when unsure; use `unclassified` rather than guessing.
- A view keeps its `sql` and `depends_on` true to each other. Editing a model
  file does not change any database.

## 3. Check

Run `python -m tools.preview` with the repository's virtual environment (see
`CLAUDE.md`). Fix what you can and run it again. For each finding left, tell the
person what it means in plain words, quoting the rule from `standards/rules.yaml`.
Do not bend a name or a description just to silence a check: if the rule seems
wrong for this case, say so, so the DA can decide.

If the change drops, renames, narrows or tightens anything, continue with the
`impact-preview` skill. Otherwise offer `model-review`, then `open-model-pr`.
