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

Use two PowerShell windows, each with its own GitHub CLI configuration.
These are operator setup commands, not steps for the project team member.

**Project team window:**

    cd D:\projects\dmc-team
    $env:GH_CONFIG_DIR = "$env:APPDATA\gh-team"
    $env:DMC_EXPECTED_LOGIN = "roquedaudt"
    Remove-Item Env:GH_TOKEN, Env:GITHUB_TOKEN -ErrorAction SilentlyContinue
    gh auth login --hostname github.com --web --git-protocol https
    gh api user --jq .login

Sign in using the project team browser profile. The result must be `roquedaudt`.
Decline any offer to configure Git authentication through `gh`; retain the
existing Git Credential Manager configuration.

**DA window:**

    cd D:\projects\data-models-catalog
    $env:GH_CONFIG_DIR = "$env:APPDATA\gh-da"
    $env:DMC_EXPECTED_LOGIN = "rdaudt"
    Remove-Item Env:GH_TOKEN, Env:GITHUB_TOKEN -ErrorAction SilentlyContinue
    gh auth login --hostname github.com --web --git-protocol https
    gh api user --jq .login

Sign in using the DA browser profile. The result must be `rdaudt`.
Again, retain Git Credential Manager for Git operations.

After both logins, repeat `gh api user --jq .login` in both windows to verify
that neither login changed the other. Verify `git remote -v` in each clone:
the HTTPS remote username must match the intended account. Separate CLI
configuration directories isolate session configuration, not OS permissions;
this is a demo setup, not a production security boundary.

**Every subsequent demo session:** repeat the `cd`, environment assignments,
token removal and identity check in each respective window, skipping
`gh auth login` if the expected identity is already active. Launch `claude`
from that window only after verification. Claude inherits these variables.
Do not switch `gh` accounts inside a running Claude session.

## 4. Install the tools in both clones

    cd D:\projects\data-models-catalog
    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt

Also install the tools in the project team clone:

    cd D:\projects\dmc-team
    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt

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
- `gh` shows the wrong account: stop Claude, check `GH_CONFIG_DIR` and
  token overrides, and authenticate again in that window. Recheck both windows.
- A push has the wrong identity: stop before opening a pull request; fix Git
  credentials and repeat the push identity test on a fresh branch.
- `cherry-pick` asks for an identity: step 1.

Then follow [the demo script](demo-script.md).
