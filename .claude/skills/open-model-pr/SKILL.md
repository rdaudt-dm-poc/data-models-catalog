---
name: open-model-pr
description: Use when a drafted data model change is ready to be sent for review as a pull request.
---

# Opening a model pull request

## Before

Verify identity before any remote write. In PowerShell run
`gh api user --jq .login` and inspect `git remote get-url origin`. In the demo,
require `DMC_EXPECTED_LOGIN` to match the actual CLI login and the username
in the HTTPS remote URL. Use `config/people.yaml` to check the role; do not
infer authorization from the person's request. Outside the demo, confirm the
intended account and use an independently verified Git credential setup.
The URL alone does not prove the pushing identity: the operator must have
completed the push identity test in `docs/demo-setup.md`. Stop if identity is
uncertain or mismatched; never switch accounts yourself.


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

Show the person the proposed model changes, impact, unresolved findings,
request title and description in plain language. Explain that submission
publishes the change to the public repository. Obtain explicit confirmation.
Recheck the identity immediately before pushing. Then perform these commands
yourself using the current session's credentials; do not delegate Git or
GitHub operations to the project team member:

    git push -u origin <branch>
    gh pr create --draft --base main --title "<title>" --body-file <file>

Open it as a draft. When the AI review passes, the checks app marks it ready and
a data architect is asked to review. A failing review stays on the draft: read
the comment, fix, and push again. After three failed reviews it is labelled for
a DA's help.

Verify the new request with `gh pr view <number> --json number,url,author,isDraft,headRefName,baseRefName`.
Check its author against the verified login, its branch against the submitted
branch, and its base against `main`. The checks app may already have marked
it ready. If creation fails after a successful push, report the partial
submission and retain the branch; check whether a request already exists
before retrying to avoid duplicates. Do not report success for a failed or
wrong-identity submission.

Return the request number, status and optional link. Explain that the official
model is unchanged until the DA approves and merges. Offer to check the review
status and explain findings in business terms when asked. Do not approve,
merge or mark a draft ready yourself.
