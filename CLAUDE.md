# data-models-catalog

Data models as code. A model change is a pull request. Automated checks and an
AI review advise, and a data architect (DA) decides. This repository holds the
models; the tools, rules and guidance come from the app repository, pinned by
`app.pin`.

@.app/authoring/CLAUDE.md

## First time here

If `.app/` is missing, the guidance above is not loaded. Run `scripts/bootstrap`
(`scripts/bootstrap.ps1` on Windows, `scripts/bootstrap.sh` elsewhere): it checks
out the app at the commit `app.pin` names, creates `.venv` and installs the
skills. Run it again whenever `app.pin` changes.

## Always, even before the guidance is loaded

- Never approve or merge a pull request, or push to `main`.
- Edit nothing outside `models/` unless a DA asked for it in this session. The
  tools, rules and skills are in the app repository; if one seems wrong, say so in
  the pull request.
- Never post a `/decision` comment for a DA without that DA's confirmation.
