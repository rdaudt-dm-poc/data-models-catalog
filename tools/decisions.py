"""DA decisions: the /decision comment and the decision log.

Usage (in CI, with GH_TOKEN, GITHUB_REPOSITORY and APP_SLUG set):
  python -m tools.decisions reply PR COMMENT_ID   answer a /decision comment
  python -m tools.decisions log PR                record a merged or closed pull request

Comment text is untrusted: it is read here through the API and never reaches a
shell. Anyone with write access can edit another person's comment, so a comment
last edited by someone other than its author does not count.
"""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

from tools.check_parse import load_change
from tools.diff_classify import classify
from tools.impact import LINEAGE, assess
from tools.lineage import FileLineage
from tools.review import _safe
from tools.routing import PEOPLE
from tools.standards import STANDARDS
from tools.validate import model_errors

LOG, BRANCH = "decisions.jsonl", "decision-log"
CHECKS = ("model-schema", "standards", "ai-review")
VERDICTS = ("approve", "approve-with-exceptions", "reject", "self-merge")
# The decisions that explain a bypass merge. Each takes a disposition per finding.
OVERRIDES = ("approve-with-exceptions", "self-merge")

_DISPOSITION = re.compile(r"(F\d+)\s*:\s*(accept|reject|defer)(?![\w-])\s*(?:[-–—]\s*)?(.*)", re.I)
_MISSED = re.compile(r"missed\s*:\s*(\S+)(?:\s+(\S+):(\d+))?\s+[-–—]\s*(.+)", re.I)
_MISREAD = re.compile(r"misread\s*:\s*(F\d+)\s+[-–—]\s*(.+)", re.I)
_REASON = re.compile(r"reason\s*:\s*(.*)", re.I)


def parse(body: str, rules: set[str], findings: list[str]):
    """(decision, []) or (None, errors). findings are the IDs the AI reported."""
    lines = [line.strip() for line in body.strip().splitlines()]
    head = re.fullmatch(r"/decision\s+(\S+)", lines[0] if lines else "")
    if not head or head[1].lower() not in VERDICTS:
        return None, [f"Start with `/decision` and one of: {', '.join(VERDICTS)}."]
    verdict = head[1].lower()
    result = {"decision": verdict, "reason": "", "findings": [], "missed": [], "misread": []}
    errors, reasoning = [], False

    def known(identifier):
        if identifier not in findings:
            errors.append(f"There is no finding {identifier} in the AI review.")

    for number, line in enumerate(lines[1:], 2):
        if not line:
            continue
        if found := _DISPOSITION.fullmatch(line):
            identifier, disposition, note = found[1].upper(), found[2].lower(), found[3].strip()
            known(identifier)
            if any(f["id"] == identifier for f in result["findings"]):
                errors.append(f"{identifier} appears twice.")
            if disposition == "reject" and not note:
                errors.append(f"{identifier}: say why the finding is wrong.")
            if disposition == "defer" and not re.search(r"#\d+", note):
                errors.append(f"{identifier}: name the issue that tracks it, such as #41.")
            result["findings"].append({"id": identifier, "disposition": disposition, "note": note})
        elif found := _MISSED.fullmatch(line):
            if found[1] not in rules:
                errors.append(f"There is no rule {found[1]} in the catalog.")
            result["missed"].append({"rule": found[1], "file": found[2] or "",
                                     "line": int(found[3] or 0), "reason": found[4]})
        elif found := _MISREAD.fullmatch(line):
            known(found[1].upper())
            result["misread"].append({"id": found[1].upper(), "reason": found[2]})
        elif found := _REASON.fullmatch(line):
            result["reason"], reasoning = found[1], True
        elif reasoning and not re.match(r"\w+\s*:", line):
            result["reason"] = f"{result['reason']} {line}".strip()
        else:
            errors.append(f"Could not read line {number}.")
    if verdict != "approve" and not result["reason"]:
        errors.append("Add a line starting `reason:`.")
    if verdict in OVERRIDES:
        missing = [i for i in findings if i not in {f["id"] for f in result["findings"]}]
        if missing:
            errors.append(f"Give a disposition (accept, reject or defer) for {', '.join(missing)}.")
    return (None, errors) if errors else (result, [])


# --- comments

def _stamp(comment: dict) -> str:
    return comment["edited"] or comment["created"]


def _untampered(comment: dict) -> bool:
    return comment["editor"] in (None, comment["author"])


def _from_app(comment: dict, app: str) -> bool:
    return comment["bot"] and comment["author"] == app and _untampered(comment)


def _role(login: str, people: dict[str, str]):
    return {name.lower(): role for name, role in people.items()}.get((login or "").lower())


def _marker(line: str, name: str):
    found = re.fullmatch(rf"<!-- {name} (\{{.*\}}) -->", line)
    return json.loads(found[1]) if found else None


def ai_state(comments: list[dict], app: str):
    """What the AI review comment says, with the time it said it. None without one."""
    for comment in comments:
        lines = comment["body"].splitlines()
        if _from_app(comment, app) and len(lines) > 1 and lines[0].startswith("<!-- ai-review "):
            data = _marker(lines[1], "ai-data")
            return {**data, "stamp": _stamp(comment)} if data else None
    return None


def _snapshot(ai) -> dict:
    return {"head": ai["head"], "findings": ai["findings"]} if ai else {"head": None, "findings": []}


def reply_marker(comment_id: int) -> str:
    return f"<!-- decision-reply comment={comment_id} -->"


def _hidden(data: dict) -> str:
    text = json.dumps(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("@", "\\u0040")
    return f"<!-- decision-data {text} -->"


def respond(comment: dict, comments: list[dict], pr: dict, people: dict, app: str,
            rules: set[str]) -> str:
    """The App's answer to one /decision comment. A recorded one carries what it was checked against."""
    ai = ai_state(comments, app)
    errors, decision = [], None
    if _role(comment["author"], people) != "da":
        errors = ["Only a data architect listed in `config/people.yaml` can record a decision."]
    elif not _untampered(comment):
        errors = ["This comment was edited by someone else. Post a new one."]
    elif pr["state"] != "open":
        errors = ["This pull request is closed and its log entry is already written."]
    elif ai and ai["head"] != pr["head"]:
        errors = ["The AI review is for an older commit. Wait for the new review, then post again."]
    else:
        snapshot = _snapshot(ai)
        decision, errors = parse(comment["body"], rules, [f["id"] for f in snapshot["findings"]])
        if errors and not ai:
            errors.append("This pull request has no AI review data. Editing its description runs the review again.")
    marker = reply_marker(comment["id"])
    if errors:
        return "\n".join([marker, "**Not recorded.**", ""] + [f"- {_safe(e)}" for e in errors]) + "\n"
    data = {"stamp": _stamp(comment), "head": snapshot["head"] or pr["head"], "findings": snapshot["findings"]}
    lines = [marker, _hidden(data), f"**Recorded: {decision['decision']}.**"]
    lines += [f"- {f['id']}: {f['disposition']}" for f in decision["findings"]]
    lines.append("\nIt goes into the decision log when the pull request is merged or closed. "
                 "If the AI review changes before then, post it again.")
    return "\n".join(lines) + "\n"


def _receipt(comment: dict, comments: list[dict], app: str):
    marker = reply_marker(comment["id"])
    for other in comments:
        lines = other["body"].splitlines()
        if _from_app(other, app) and len(lines) > 1 and lines[0] == marker:
            data = _marker(lines[1], "decision-data")
            if data and data["stamp"] == _stamp(comment):
                return data
    return None


def decisions_on(pr: dict, comments: list[dict], people: dict, app: str, rules: set[str]) -> list[dict]:
    """Every DA decision that holds up, oldest first. current: it matches what was merged or closed."""
    ai = ai_state(comments, app)
    found = []
    for comment in sorted(comments, key=_stamp):
        if not (comment["body"].lstrip().startswith("/decision") and not comment["bot"]
                and _role(comment["author"], people) == "da" and _untampered(comment)):
            continue
        snapshot = _receipt(comment, comments, app)
        if snapshot is None:
            # No answer yet (merged straight after posting): only the current review can vouch for it.
            if ai and _stamp(comment) < ai["stamp"]:
                continue
            snapshot = _snapshot(ai)
            snapshot["head"] = snapshot["head"] or pr["head"]
        decision, _ = parse(comment["body"], rules, [f["id"] for f in snapshot["findings"]])
        if decision:
            current = (snapshot["head"] == pr["head"]
                       and snapshot["findings"] == (ai["findings"] if ai else []))
            found.append({**decision, "current": current,
                          "rules": {f["id"]: f["rule"] for f in snapshot["findings"]}})
    return found


# --- the record

def merge_kind(pr: dict, reviews: list[dict], checks: dict[str, str], people: dict) -> str:
    """normal: a data architect other than the author approved this commit and the checks passed."""
    latest = {r["author"]: r for r in reviews if r["state"] != "COMMENTED"}
    approved = any(r["state"] == "APPROVED" and r["commit"] == pr["head"]
                   and login.lower() != pr["author"].lower() and _role(login, people) == "da"
                   for login, r in latest.items())
    green = all(checks.get(name) == "success" for name in CHECKS)
    return "normal" if approved and green else "bypass"


def record(pr: dict, comments: list[dict], reviews: list[dict], checks: dict[str, str],
           people: dict, app: str, rules: set[str], change: dict) -> dict:
    """One line of the log. change: change_classes, impact and models of the pull request."""
    ai = ai_state(comments, app)
    merged = pr["merged"]
    # The verdict of a merge is only the one on the merged commit.
    verdict = ai if ai and (not merged or ai["head"] == pr["head"]) else {}
    decisions = decisions_on(pr, comments, people, app, rules)
    rejections = [d for d in decisions if d["decision"] == "reject"]
    rejected = bool(rejections) or any(
        r["state"] == "CHANGES_REQUESTED" and _role(r["author"], people) == "da" for r in reviews)
    current = next((d for d in reversed(decisions) if d["current"]), None)
    merge = merge_kind(pr, reviews, checks, people) if merged else None
    chosen, name = None, None
    if merge == "bypass":
        if current and current["decision"] in OVERRIDES:
            chosen, name = current, current["decision"]
    elif merge == "normal":
        chosen = current if current and current["decision"] != "reject" else None
        name = chosen["decision"] if chosen else "approve"
    elif rejected:
        chosen, name = (rejections[-1] if rejections else None), "reject"
    return {
        "pr": pr["number"],
        "origin": _role(pr["author"], people),
        "author": pr["author"],
        "merged_by": pr["merged_by"] if merged else None,
        "merge": merge,
        "rules_sha": verdict.get("rules_sha"),
        "ai_verdict": verdict.get("verdict"),
        "ai_runs": ai["runs"] if ai else 0,
        **change,
        "decision": name,
        "rejected": rejected,
        "findings": [{"id": f["id"], "rule": chosen["rules"][f["id"]],
                      "disposition": f["disposition"], "note": f["note"]}
                     for f in (chosen["findings"] if chosen else [])],
        "missed": [m for d in decisions for m in d["missed"]],
        "misread": [{"id": m["id"], "rule": d["rules"][m["id"]], "reason": m["reason"]}
                    for d in decisions for m in d["misread"]],
        "reason": chosen["reason"] if chosen else "",
        "opened_at": pr["created_at"],
        "merged_at": pr["merged_at"],
        "closed_at": pr["closed_at"],
    }


def missing_issue(entry: dict):
    """(title, body) for a bypass merge nobody explained, else None."""
    if entry["merge"] != "bypass" or entry["decision"]:
        return None
    number = entry["pr"]
    return (f"Missing DA decision for #{number}",
            f"#{number} was merged through the bypass without a `/decision` comment that matches "
            f"what was merged ({' or '.join(OVERRIDES)}).\n\nThe log entry is written without a "
            "reason. Record here why it was merged, then close this issue.\n")


def append(text: str, entry: dict):
    """The log with the entry added, or None when this close is already in it."""
    for line in text.splitlines():
        if line.strip():
            old = json.loads(line)
            if (old["pr"], old["closed_at"]) == (entry["pr"], entry["closed_at"]):
                return None
    if text and not text.endswith("\n"):
        text += "\n"
    return text + json.dumps(entry) + "\n"


def describe_change(base: str, head: str) -> dict:
    base_texts, head_texts = load_change(base, head)
    models = sum(base_texts.get(p) != head_texts.get(p) for p in base_texts.keys() | head_texts.keys())
    classes, impact = [], None
    if models and not model_errors(head_texts):
        load = lambda files: {path: yaml.safe_load(text) for path, text in files.items()}
        before = load(base_texts)
        impacts = assess(classify(before, load(head_texts)), before, FileLineage.from_file(LINEAGE))
        classes = sorted({i.change.kind for i in impacts})
        impact = {"breaking": sum(i.rating == "breaking" for i in impacts),
                  "lineage_synthetic": any(h.synthetic for i in impacts for h in i.hits)}
    return {"change_classes": classes, "impact": impact, "models": models}


# --- GitHub

class GitHubError(Exception):
    pass


def _gh(*args: str, payload: dict | None = None) -> str:
    if payload is not None:
        args += ("--input", "-")
    done = subprocess.run(["gh", "api", *args], capture_output=True, encoding="utf-8",
                          input=None if payload is None else json.dumps(payload))
    if done.returncode:
        raise GitHubError(done.stderr.strip())
    return done.stdout


def _all(path: str, jq: str = ".[]") -> list:
    return [json.loads(line) for line in
            _gh(path, "--paginate", "--jq", f"{jq} | @json").splitlines() if line]


_COMMENTS = """query($owner:String!,$name:String!,$number:Int!,$cursor:String){
  repository(owner:$owner,name:$name){pullRequest(number:$number){
    comments(first:100,after:$cursor){pageInfo{hasNextPage endCursor}
      nodes{databaseId body createdAt lastEditedAt author{login __typename} editor{login}}}}}}"""


def fetch_comments(repo: str, number: int) -> list[dict]:
    owner, name = repo.split("/")
    comments, cursor = [], None
    while True:
        args = ["graphql", "-f", f"query={_COMMENTS}", "-f", f"owner={owner}", "-f", f"name={name}",
                "-F", f"number={number}"]
        if cursor:
            args += ["-f", f"cursor={cursor}"]
        page = json.loads(_gh(*args))["data"]["repository"]["pullRequest"]["comments"]
        for node in page["nodes"]:
            author = node["author"] or {}
            comments.append({"id": node["databaseId"], "body": node["body"],
                             "author": author.get("login"), "bot": author.get("__typename") == "Bot",
                             "editor": (node["editor"] or {}).get("login"),
                             "created": node["createdAt"], "edited": node["lastEditedAt"]})
        if not page["pageInfo"]["hasNextPage"]:
            return comments
        cursor = page["pageInfo"]["endCursor"]


def fetch_pull(repo: str, number: int) -> dict:
    pr = json.loads(_gh(f"repos/{repo}/pulls/{number}"))
    return {"number": number, "author": pr["user"]["login"],
            "merged_by": (pr["merged_by"] or {}).get("login"), "head": pr["head"]["sha"],
            "base": f"{pr['merge_commit_sha']}^1" if pr["merged"] else pr["base"]["sha"],
            **{key: pr[key] for key in ("state", "merged", "created_at", "merged_at", "closed_at")}}


def _write_log(repo: str, entry: dict) -> bool:
    path = f"repos/{repo}/contents/{LOG}"
    for attempt in range(5):
        sha = json.loads(_gh(f"{path}?ref={BRANCH}"))["sha"]
        text = append(_gh(f"{path}?ref={BRANCH}", "-H", "Accept: application/vnd.github.raw+json"), entry)
        if text is None:
            return False
        try:
            _gh(path, "-X", "PUT", "--silent", payload={
                "message": f"log: pull request {entry['pr']}", "branch": BRANCH, "sha": sha,
                "content": base64.b64encode(text.encode()).decode()})
            return True
        except GitHubError:
            if attempt == 4:  # another entry kept getting in first
                raise
    return False


def _open_issue(repo: str, app: str, entry: dict) -> None:
    issue = missing_issue(entry)
    if not issue:
        return
    title, body = issue
    if title in _all(f"repos/{repo}/issues?state=all&creator={app}%5Bbot%5D&per_page=100", ".[] | .title"):
        return
    made = json.loads(_gh(f"repos/{repo}/issues", payload={"title": title, "body": body}))
    # Separately, so that an unassignable login cannot stop the issue.
    _gh(f"repos/{repo}/issues/{made['number']}/assignees", "--silent",
        payload={"assignees": [entry["merged_by"]]})


def main() -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    reply = commands.add_parser("reply")
    reply.add_argument("pr", type=int)
    reply.add_argument("comment", type=int)
    commands.add_parser("log").add_argument("pr", type=int)
    args = parser.parse_args()

    repo, app = os.environ["GITHUB_REPOSITORY"], os.environ["APP_SLUG"]
    people = yaml.safe_load(PEOPLE.read_text(encoding="utf-8"))
    rules = {r["id"] for r in yaml.safe_load((STANDARDS / "rules.yaml").read_text(encoding="utf-8"))}
    pr, comments = fetch_pull(repo, args.pr), fetch_comments(repo, args.pr)

    if args.command == "reply":
        comment = next((c for c in comments if c["id"] == args.comment), None)
        if comment is None or not comment["body"].lstrip().startswith("/decision"):
            return 0
        body = respond(comment, comments, pr, people, app, rules)
        marker = reply_marker(comment["id"])
        old = next((c for c in comments if c["bot"] and c["author"] == app
                    and c["body"].startswith(marker)), None)
        if old:
            _gh(f"repos/{repo}/issues/comments/{old['id']}", "-X", "PATCH", "--silent", payload={"body": body})
        else:
            _gh(f"repos/{repo}/issues/{args.pr}/comments", "--silent", payload={"body": body})
        print(ascii(body.splitlines()))
        return 0

    reviews = _all(f"repos/{repo}/pulls/{args.pr}/reviews?per_page=100",
                   ".[] | {author: .user.login, state, commit: .commit_id}")
    runs = _all(f"repos/{repo}/commits/{pr['head']}/check-runs?per_page=100",
                ".check_runs[] | {id, name, conclusion, app: .app.slug}")
    checks = {r["name"]: r["conclusion"] for r in sorted(runs, key=lambda r: r["id"]) if r["app"] == app}
    subprocess.run(["git", "fetch", "--no-tags", "origin", f"refs/pull/{args.pr}/head"], check=True)
    entry = record(pr, comments, reviews, checks, people, app, rules,
                   describe_change(pr["base"], pr["head"]))
    print(json.dumps(entry))
    print("logged" if _write_log(repo, entry) else "already in the log")
    _open_issue(repo, app, entry)
    return 0


if __name__ == "__main__":
    sys.exit(main())
