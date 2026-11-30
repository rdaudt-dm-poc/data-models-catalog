from tools import metrics


def entry(pr, origin="project", verdict="recommended", decision="approve", merge="normal", **more):
    return {"pr": pr, "origin": origin, "ai_verdict": verdict, "decision": decision, "merge": merge,
            "rejected": False, "findings": [], "missed": [], "misread": [], "ai_runs": 1, "models": 1,
            "opened_at": "2026-12-01T00:00:00Z", "merged_at": "2026-12-01T10:00:00Z",
            "closed_at": "2026-12-01T10:00:00Z", **more}


def test_results_are_split_by_origin():
    result = metrics.compute([
        entry(1),
        entry(2, rejected=True, missed=[{"rule": "K-02"}], ai_runs=3),
        entry(3, "da", "not_recommended", "self-merge", "bypass",
              findings=[{"rule": "N-03", "disposition": "reject"}]),
    ])
    project, da = result["project"], result["da"]
    assert project["pull_requests"] == 2 and da["pull_requests"] == 1
    assert project["agreement"] == (1, 2) and da["agreement"] == (0, 1)
    assert project["missed"] == {"K-02": 1} and da["rejected_findings"] == {"N-03": 1}
    assert (da["bypass"], da["self_merge"]) == (1, 1)
    assert project["ai_runs"] == 2.0 and project["hours"] == 10.0


def test_agreeing_to_a_red_review_and_closing_counts_as_agreement():
    closed = entry(1, verdict="not_recommended", decision="reject", merge=None, merged_at=None, rejected=True)
    assert metrics.compute([closed])["project"]["agreement"] == (1, 1)


def test_only_the_last_line_of_a_pull_request_counts_and_tool_changes_do_not():
    result = metrics.compute([entry(1, merge="bypass"), entry(1), entry(2, models=0), entry(3)], since=1)
    assert result["project"]["pull_requests"] == 2
    assert result["project"]["bypass"] == 0
    assert metrics.compute([entry(1), entry(3)], since=2)["project"]["pull_requests"] == 1


def test_an_empty_log_prints():
    assert "No model pull requests" in metrics.render(metrics.compute([]))
    assert "N-03" in metrics.render(metrics.compute(
        [entry(1, findings=[{"rule": "N-03", "disposition": "reject"}])]))
