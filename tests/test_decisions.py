import json

import pytest

from tools import decisions, review

RULES = {"N-03", "K-02", "D-01"}
PEOPLE = {"boss": "da", "dev": "project"}
APP = "checks-app"
HEAD = "a" * 40
EARLY, MIDDLE, LATE = "2026-12-01T10:00:00Z", "2026-12-01T11:00:00Z", "2026-12-01T12:00:00Z"
FINDINGS = [{"id": "F1", "rule": "N-03", "severity": "blocking"},
            {"id": "F2", "rule": "D-01", "severity": "advisory"}]
OVERRIDE = """/decision approve-with-exceptions
F1: reject - N-03 exempts legacy names
F2: defer - #41
reason: Only DA available."""
REJECT = """/decision reject
missed: K-02 models/AW/S/Order.yaml:30 - wrong cardinality
misread: F2 - D-01 applies to views too
reason: Fix the cardinality."""


def parse(body, findings=("F1", "F2")):
    return decisions.parse(body, RULES, list(findings))


# --- the command

def test_dispositions_are_read():
    decision, errors = parse(OVERRIDE.replace("\n", "\r\n"))
    assert not errors
    assert decision["decision"] == "approve-with-exceptions"
    assert decision["reason"] == "Only DA available."
    assert [(f["id"], f["disposition"]) for f in decision["findings"]] == [("F1", "reject"), ("F2", "defer")]


def test_missed_and_misread_are_read():
    decision, errors = parse(REJECT)
    assert not errors
    assert decision["missed"] == [{"rule": "K-02", "file": "models/AW/S/Order.yaml", "line": 30,
                                   "reason": "wrong cardinality"}]
    assert decision["misread"] == [{"id": "F2", "reason": "D-01 applies to views too"}]


def test_a_reason_may_run_over_several_lines():
    decision, errors = parse("/decision reject\nreason: one\ntwo")
    assert not errors and decision["reason"] == "one two"


def test_a_plain_approval_needs_nothing_else():
    assert parse("/decision approve") == ({"decision": "approve", "reason": "", "findings": [],
                                           "missed": [], "misread": []}, [])


@pytest.mark.parametrize("body, expected", [
    ("/decision", "Start with"),
    ("/decision merge-it\nreason: x", "Start with"),
    ("/decision reject", "reason:"),
    ("/decision reject\nreason: x\nF9: accept", "no finding F9"),
    ("/decision reject\nreason: x\nmisread: F9 - y", "no finding F9"),
    ("/decision reject\nreason: x\nmissed: Z-99 - y", "no rule Z-99"),
    ("/decision reject\nreason: x\nF1: maybe", "Could not read line 3"),
    ("/decision reject\nreason: x\nF1: reject", "F1: say why"),
    ("/decision reject\nreason: x\nF1: defer - later", "F1: name the issue"),
    ("/decision reject\nreason: x\nF1: accept\nF1: accept", "F1 appears twice"),
    ("/decision self-merge\nreason: x\nF1: accept", "F2"),
    ("/decision approve-with-exceptions\nreason: x", "F1, F2"),
])
def test_a_command_that_cannot_be_recorded_says_why(body, expected):
    decision, errors = parse(body)
    assert decision is None
    assert expected in " ".join(errors)


# --- what the AI said

def ai_comment(findings=FINDINGS, head=HEAD, at=EARLY, runs=2, **more):
    data = {"verdict": "not_recommended", "rules_sha": "abc", "head": head, "runs": runs, "findings": findings}
    body = f"<!-- ai-review failures=1 -->\n<!-- ai-data {json.dumps(data)} -->\n## AI review\n"
    return {"id": 1, "author": APP, "bot": True, "editor": None, "body": body,
            "created": EARLY, "edited": at, **more}


def said(body, identifier=2, author="boss", at=MIDDLE, **more):
    return {"id": identifier, "author": author, "bot": False, "editor": None, "body": body,
            "created": at, "edited": None, **more}


def test_the_review_comment_can_be_read_back():
    result = {"verdict": "recommended", "rules_sha": "abc", "observations": [], "findings": [
        {"id": "F1", "rule": "D-01", "file": "", "line": 1, "severity": "advisory",
         "message": "<!-- ai-data {} -->", "suggestion": ""}]}
    body = review.comment(result, 0, HEAD, runs=3)
    state = decisions.ai_state([ai_comment(body=body)], APP)
    assert (state["verdict"], state["runs"], state["head"]) == ("recommended", 3, HEAD)
    assert state["findings"] == [{"id": "F1", "rule": "D-01", "severity": "advisory"}]


@pytest.mark.parametrize("change", [{"author": "boss", "bot": False}, {"editor": "dev"}])
def test_a_review_comment_someone_else_wrote_or_edited_is_ignored(change):
    assert decisions.ai_state([ai_comment(**change)], APP) is None


# --- the reply to a comment

def reply(comment, others=(), head=HEAD, state="open"):
    pr = {"head": head, "state": state}
    return decisions.respond(comment, [ai_comment(), comment, *others], pr, PEOPLE, APP, RULES)


def test_only_a_data_architect_may_decide():
    text = reply(said(OVERRIDE, author="dev"))
    assert "Not recorded" in text and "data architect" in text
    assert "decision-data" not in text


def test_an_unknown_finding_gets_an_error():
    assert "no finding F9" in reply(said("/decision reject\nreason: x\nF9: accept"))


def test_a_decision_written_for_an_older_commit_is_refused():
    assert "older commit" in reply(said(OVERRIDE), head="b" * 40)


def test_a_decision_after_the_pull_request_closed_is_refused():
    assert "closed" in reply(said(OVERRIDE), state="closed")


def test_an_edit_by_someone_else_is_refused():
    assert "edited by someone else" in reply(said(OVERRIDE, editor="dev", edited=LATE))


def test_a_recorded_decision_is_acknowledged():
    text = reply(said(OVERRIDE))
    assert text.startswith("<!-- decision-reply comment=2 -->")
    assert "**Recorded: approve-with-exceptions.**" in text


def test_text_in_a_reply_cannot_mention_or_close_the_data_marker():
    text = reply(said("/decision reject\nreason: x\n@dev --> <!-- ai-data"))
    assert "@dev" not in text and "<!-- ai-data" not in text


# --- the log record

def pull(**more):
    return {"number": 7, "author": "boss", "merged_by": "boss", "head": HEAD, "state": "closed",
            "merged": True, "created_at": EARLY, "merged_at": LATE, "closed_at": LATE, **more}


GREEN = {"model-schema": "success", "standards": "success", "ai-review": "success"}
RED = dict(GREEN, **{"ai-review": "failure"})


def approval(login="boss", state="APPROVED", commit=HEAD):
    return {"author": login, "state": state, "commit": commit}


def record(comments, pr=None, reviews=(), checks=RED):
    return decisions.record(pr or pull(), [ai_comment(), *comments], list(reviews), checks,
                            PEOPLE, APP, RULES, {"change_classes": ["added"], "impact": None, "models": 1})


def test_a_bypass_merge_with_a_decision():
    entry = record([said(OVERRIDE)])
    assert (entry["pr"], entry["origin"], entry["merge"]) == (7, "da", "bypass")
    assert (entry["decision"], entry["ai_verdict"], entry["ai_runs"]) == ("approve-with-exceptions", "not_recommended", 2)
    assert entry["findings"][0] == {"id": "F1", "rule": "N-03", "disposition": "reject",
                                    "note": "N-03 exempts legacy names"}
    assert decisions.missing_issue(entry) is None


def test_a_bypass_merge_without_a_decision_asks_for_one():
    entry = record([])
    assert (entry["merge"], entry["decision"]) == ("bypass", None)
    title, body = decisions.missing_issue(entry)
    assert title == "Missing DA decision for #7" and "#7" in body


@pytest.mark.parametrize("body", ["/decision approve", "/decision reject\nreason: no"])
def test_approve_or_reject_does_not_explain_a_bypass(body):
    assert record([said(body)])["decision"] is None


@pytest.mark.parametrize("comment", [
    said(OVERRIDE, author="dev"),
    said(OVERRIDE, editor="dev", edited=MIDDLE),
    said(OVERRIDE, at="2026-12-01T09:00:00Z"),  # written before the review
])
def test_a_decision_that_does_not_count(comment):
    assert record([comment])["decision"] is None


def test_the_latest_decision_wins():
    first = said(OVERRIDE)
    second = said(OVERRIDE.replace("approve-with-exceptions", "self-merge"), identifier=3, at=LATE)
    assert record([second, first])["decision"] == "self-merge"


def test_a_rejected_round_is_kept_when_the_pull_request_is_later_approved():
    comment = said(REJECT, at=MIDDLE)
    receipt_text = reply(comment)
    receipt = {"id": 3, "author": APP, "bot": True, "editor": None, "body": receipt_text,
               "created": MIDDLE, "edited": None}
    later = ai_comment(findings=[], head="c" * 40, at=LATE)
    entry = decisions.record(pull(head="c" * 40, author="dev"), [later, comment, receipt],
                             [approval(commit="c" * 40)], GREEN, PEOPLE, APP, RULES,
                             {"change_classes": [], "impact": None, "models": 1})
    assert (entry["merge"], entry["decision"], entry["rejected"]) == ("normal", "approve", True)
    assert entry["missed"][0]["rule"] == "K-02"
    assert entry["misread"] == [{"id": "F2", "rule": "D-01", "reason": "D-01 applies to views too"}]
    assert entry["findings"] == []


@pytest.mark.parametrize("reviews, checks, expected", [
    ([approval()], GREEN, "normal"),
    ([approval(login="dev")], GREEN, "bypass"),          # not a DA
    ([approval(commit="b" * 40)], GREEN, "bypass"),      # approved an older commit
    ([approval(), approval(state="CHANGES_REQUESTED")], GREEN, "bypass"),
    ([approval()], RED, "bypass"),
    ([approval()], {}, "bypass"),
])
def test_merge_classification(reviews, checks, expected):
    assert record([], pull(author="dev"), reviews, checks)["merge"] == expected


def test_an_author_cannot_approve_their_own_merge():
    assert record([], reviews=[approval()], checks=GREEN)["merge"] == "bypass"


def test_a_closed_pull_request_records_the_rejection():
    pr = pull(merged=False, merged_by=None, merged_at=None, author="dev")
    entry = record([], pr, [approval(state="CHANGES_REQUESTED")])
    assert (entry["merge"], entry["decision"], entry["rejected"]) == (None, "reject", True)
    assert entry["ai_verdict"] == "not_recommended"
    assert decisions.missing_issue(entry) is None
    assert record([], pr)["decision"] is None


def test_a_review_of_an_older_commit_is_not_the_verdict_of_the_merge():
    entry = record([], pull(head="b" * 40))
    assert (entry["ai_verdict"], entry["rules_sha"]) == (None, None)


def test_the_log_gets_one_line_per_close():
    entry = record([])
    text = decisions.append("", entry)
    assert json.loads(text) == entry and text.endswith("\n")
    assert decisions.append(text, entry) is None
    assert len(decisions.append(text, dict(entry, closed_at=EARLY)).splitlines()) == 2
