# Demo setup on another workstation

For Windows and PowerShell. Run commands one line at a time. Do this before the
day of the demo: it has not been tried on a second machine.

Nothing has to be installed for the AI skills. They are in the repository
(`.claude/skills/`, with `CLAUDE.md`) and Claude Code loads them when it is run
inside a clone.

## You need

| Tool | Check with |
|---|---|
| Git for Windows, with Git Credential Manager | `git --version` and `git credential-manager --version` |
| Python 3.12 (CI uses it; the tests also passed on 3.14) | `python --version` |
| GitHub CLI | `gh --version` |
| Claude Code, signed in | `claude --version` |

You also need to be able to sign in to both GitHub accounts, including any
second factor:

| Account | Role in the demo |
|---|---|
| `rdaudt` | Data architect (DA) |
| `roquedaudt` | Project team |

Prepare two browser windows that stay signed in to different accounts, for
example a normal window for `rdaudt` and a private window or second profile for
`roquedaudt`.

## 1. Tell Git who you are

Needed for the commits the demo script makes.

    git config --global user.name "Your Name"
    git config --global user.email "you@example.com"

## 2. Clone twice

One clone per role. The account in the URL tells Git whose sign-in to use. The
paths match the demo script; if you use others, adjust the script's commands.

    git clone https://rdaudt@github.com/rdaudt-dm-poc/data-models-catalog.git D:\projects\data-models-catalog
    git clone https://roquedaudt@github.com/rdaudt-dm-poc/data-models-catalog.git D:\projects\dmc-team

The repository is public, so cloning does not ask you to sign in.

## 3. Sign in

Git, once for each account. Each run shows a code: enter it in the browser
window signed in as that account.

    git credential-manager github login --device
    git credential-manager github login --device
    git credential-manager github list

The list should show `rdaudt` and `roquedaudt`.

The GitHub CLI, as the DA only:

    gh auth login
    gh api user --jq .login

The second command must print `rdaudt`. `gh` always acts as this account, in
either clone, so open project team pull requests and issues in the browser.

## 4. Install the tools in the DA clone

    cd D:\projects\data-models-catalog
    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt

For AI-assisted authoring in the project team clone, do the same there.

## 5. Check the setup

In the DA clone:

    .venv\Scripts\python -m pytest -q
    git fetch origin
    .venv\Scripts\python -m tools.metrics
    git branch -r --list "origin/seed/*"

Expected: all tests pass, the metrics print, and nine `seed/` branches are listed.
The metrics already count earlier test pull requests; the demo script shows how
to leave them out.

Run `claude` in each clone once and accept the question about trusting the
folder.

Sign-in and push rights show only on a push. Check both with a branch you delete
straight away. In each clone:

    git push origin origin/main:refs/heads/setup-check
    git push origin --delete setup-check

Then open the repository's **Activity** page and confirm that the push from the
team clone shows `roquedaudt` and the one from the DA clone shows `rdaudt`. If
both show the same account, fix it before the demo: a DA's approval does not
count on a branch the DA pushed.

## Do not copy or set up

- **The checks app's private key** (`.pem`). GitHub holds it as a secret.
- **An Anthropic API key for the AI review.** It runs on GitHub.
- **SQL Server.** The models are already in the repository.

## If it goes wrong

- Git pushed as the wrong account: `git credential-manager github logout <account>`,
  then sign in again as in step 3.
- `gh` shows the wrong account: `gh auth logout`, then `gh auth login`.
- `cherry-pick` asks for an identity: step 1.

Then follow [the demo script](demo-script.md).
