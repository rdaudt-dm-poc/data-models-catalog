---
name: open-model-pr
description: Use when a drafted data model change is ready to be sent for review as a pull request.
---

# Opening a model pull request

## Before

1. Run `python -m tools.preview` (see `CLAUDE.md`). A change that fails
   model-schema is not ready. Blocking standards findings may go to review only
   if the person says so, knowing the pull request cannot pass with them.
2. Check `git status` and the branch. The change belongs on a `model/<short-topic>`
   branch from an up-to-date `origin/main`; if it is elsewhere, move it first.
3. Commit only the model files of this change.
4. Offer the `model-review` skill, which predicts the AI review in CI. It reads
   commits, so it comes after the commit; commit again if it leads to fixes.

## Describe

- Write the description from `.github/pull_request_template.md`:
  - **Summary:** what changes and why, in business terms.
  - **Change classes:** as `tools.preview` reports them.
  - A line starting `Justification:` for anything dropped, renamed, narrowed or
    tightened that is used downstream, with the person's own reason. Add the
    views they accept as broken.
  - `Closes #<number>` when the change answers a request issue. Ask whether
    there is one.
- Check the description with `python -m tools.preview --body <file>`.

## Open it

Show the person the title, the description and the files, and ask before pushing:
the repository is public. Then:

    git push -u origin <branch>
    gh pr create --draft --base main --title "<title>" --body-file <file>

Open it as a draft. When the AI review passes, the checks app marks it ready and
a data architect is asked to review. A failing review stays on the draft: read
the comment, fix, and push again. After three failed reviews it is labelled for
a DA's help.

Give the person the link and say what happens next.
