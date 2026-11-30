import copy
from pathlib import Path

import pytest
import yaml

from tools import checks
from tools.rules_md import render
from tools.lineage import FileLineage
from tools.standards import CHANGE_RULES, change_findings, new_findings, report

ROOT = Path(__file__).parent.parent
RULES = yaml.safe_load((ROOT / "standards" / "rules.yaml").read_text(encoding="utf-8"))
EXCEPTIONS = yaml.safe_load((ROOT / "standards" / "exceptions.yaml").read_text(encoding="utf-8"))


def attribute(name, type_="int", description="Something.", classification="internal",
              table="aw.s.invoice"):
    return {
        "id": f"{table}.{name.lower()}",
        "logical": {"name": name, "description": description},
        "physical": {"name": name, "type": type_, "nullable": False},
        "classification": classification,
    }


def invoice(**changes):
    return {
        "id": "aw.s.invoice", "kind": "table",
        "logical": {"name": "Invoice", "description": "A bill."},
        "physical": {"platform": "sqlserver", "service": "x", "database": "AW",
                     "schema": "S", "name": "Invoice"},
        "owner": "s-team",
        "attributes": [attribute("InvoiceID")],
        "keys": {"primary": ["InvoiceID"], "unique": []},
        "relationships": [],
        **changes,
    }


def with_column(*args, **kwargs):
    model = invoice()
    model["attributes"].append(attribute(*args, **kwargs))
    return model


def renamed(name):
    model = invoice()
    model["physical"]["name"] = name
    model["keys"]["primary"] = [f"{name}ID"]
    model["attributes"] = [attribute(f"{name}ID")]
    return model


def keyed(name):
    return invoice(attributes=[attribute(name)], keys={"primary": [name], "unique": []})


def rules_hit(model, base=None):
    found = new_findings(base or {}, {"models/x.yaml": model}, RULES, [])
    return sorted({finding.rule for finding in found})


def test_a_clean_table_has_no_findings():
    assert rules_hit(invoice()) == []


@pytest.mark.parametrize("model, rule", [
    (renamed("invoice_line"), "N-01"),
    (renamed("Invoices"), "N-01"),
    (with_column("due_date"), "N-02"),
    (keyed("InvoiceKey"), "N-03"),
    (with_column("OrderQty"), "N-05"),
    (with_column("Order"), "N-05"),
    (with_column("Total", description=""), "D-01"),
    (invoice(logical={"name": "Invoice", "description": " "}), "D-01"),
    (invoice(keys={"primary": [], "unique": []}), "K-01"),
    (with_column("Notes", "ntext"), "T-01"),
    (with_column("Paid", "bit"), "T-02"),
    (with_column("EmailAddress", "nvarchar(50)", classification="unclassified"), "C-01"),
])
def test_each_deterministic_rule_catches_its_case(model, rule):
    assert rule in rules_hit(model)


@pytest.mark.parametrize("model", [
    renamed("Address"), renamed("OrderStatus"),
    with_column("PaidFlag", "bit"),
    with_column("EmailAddress", "nvarchar(50)", classification="pii"),
    with_column("EmailPromotion"),
], ids=["Address", "Status", "flag", "classified", "not-personal"])
def test_look_alikes_are_not_flagged(model):
    assert rules_hit(model) == []


def test_a_header_table_drops_the_suffix_in_its_key():
    model = renamed("InvoiceHeader")
    model["keys"]["primary"] = ["InvoiceID"]
    model["attributes"] = [attribute("InvoiceID")]

    assert rules_hit(model) == []


def customer_and_invoice(column, type_="int", target="CustomerID"):
    customer = invoice(id="aw.s.customer", attributes=[attribute("CustomerID", table="aw.s.customer")],
                       keys={"primary": ["CustomerID"], "unique": []})
    customer["physical"] = {**customer["physical"], "name": "Customer"}
    model = with_column(column, type_)
    model["relationships"] = [{"id": "aw.rel.i__c", "to": "aw.s.customer",
                               "columns": {column: target}, "cardinality": "many-to-one"}]
    return {"models/c.yaml": customer, "models/i.yaml": model}


@pytest.mark.parametrize("models, expected", [
    (customer_and_invoice("CustomerID"), []),
    (customer_and_invoice("BillToCustomerID"), []),
    (customer_and_invoice("BuyerID"), ["N-04"]),
    (customer_and_invoice("CustomerID", "bigint"), ["K-02"]),
    (customer_and_invoice("OldMissing", target="Missing"), ["K-02"]),
], ids=["same", "role-prefix", "name", "type", "missing-column"])
def test_relationship_rules(models, expected):
    assert sorted({f.rule for f in new_findings({}, models, RULES, [])}) == expected


def test_a_violation_already_on_main_is_not_reported_but_a_new_one_is():
    legacy = with_column("rowversion_old")
    changed = copy.deepcopy(legacy)
    changed["attributes"].append(attribute("new_one"))

    found = new_findings({"models/x.yaml": legacy}, {"models/x.yaml": changed}, RULES, [])

    assert [f.element for f in found] == ["aw.s.invoice.new_one"]


def test_renaming_a_bad_column_to_another_bad_name_is_reported():
    legacy = with_column("due_date")
    changed = copy.deepcopy(legacy)
    changed["attributes"][1]["physical"]["name"] = "due_day"

    assert rules_hit(changed, base={"models/x.yaml": legacy}) == ["N-02"]


def test_a_standing_exception_silences_only_its_rule_and_element():
    model = with_column("rowguid", "uniqueidentifier")
    exceptions = [{"rule": "N-02", "element": "*.rowguid", "reason": "x"}]

    assert new_findings({}, {"models/x.yaml": model}, RULES, exceptions) == []
    assert rules_hit(model) == ["N-02"]


def test_report_fails_on_blocking_findings_and_points_at_the_line():
    text = "id: aw.s.invoice\nattributes:\n- id: aw.s.invoice.due_date\n"
    model = with_column("due_date")
    found = new_findings({}, {"models/x.yaml": model}, RULES, [])

    payload = report(found, {"models/x.yaml": text})

    assert payload["conclusion"] == "failure"
    annotation = payload["output"]["annotations"][0]
    assert (annotation["path"], annotation["start_line"]) == ("models/x.yaml", 3)
    assert annotation["annotation_level"] == "failure"
    assert "N-02" in payload["output"]["summary"]


def test_advisory_findings_alone_do_not_fail_the_check():
    found = new_findings({}, {"models/x.yaml": with_column("Paid", "bit")}, RULES, [])

    payload = report(found, {"models/x.yaml": ""})

    assert payload["conclusion"] == "success"
    assert payload["output"]["annotations"][0]["annotation_level"] == "warning"


def test_every_deterministic_rule_has_a_check_or_says_why_not():
    enforced = {r["id"] for r in RULES
                if r["enforcement"] in ("deterministic", "both") and "not_enforced" not in r}

    assert enforced == set(checks.CHECKS) | CHANGE_RULES


def test_rules_md_is_up_to_date():
    assert (ROOT / "standards" / "RULES.md").read_text(encoding="utf-8") == render(RULES)


def real_models():
    return {p.relative_to(ROOT).as_posix(): yaml.safe_load(p.read_text(encoding="utf-8"))
            for p in (ROOT / "models").rglob("*.yaml")}


def test_demo_scenario_1_a_clean_added_column_is_green():
    base = real_models()
    head = copy.deepcopy(base)
    order = head["models/AdventureWorks2019/Sales/SalesOrderHeader.yaml"]
    order["attributes"].append(attribute(
        "PromoCode", "nvarchar(20)", table="aw2019.sales.sales_order_header"))

    assert new_findings(base, head, RULES, EXCEPTIONS) == []


def test_demo_scenario_5_a_wrongly_named_key_breaks_only_n_03():
    base = real_models()
    target = invoice(
        id="aw2019.sales.sales_territory_target",
        attributes=[attribute("TerritoryTargetKey", table="aw2019.sales.sales_territory_target")],
        keys={"primary": ["TerritoryTargetKey"], "unique": []})
    target["physical"] = {**target["physical"], "name": "SalesTerritoryTarget"}
    head = {**base, "models/AdventureWorks2019/Sales/SalesTerritoryTarget.yaml": target}

    assert [f.rule for f in new_findings(base, head, RULES, EXCEPTIONS)] == ["N-03"]


# YAML 1.1 reads bare words such as Null or On as other types.
def test_every_word_list_in_the_catalog_holds_only_text():
    for rule in RULES:
        for words in rule.get("params", {}).values():
            assert all(isinstance(word, str) for word in words), rule["id"]


def test_i_01_asks_for_a_justification_when_something_downstream_uses_the_change():
    base = {"models/x.yaml": with_column("Total")}
    head = {"models/x.yaml": invoice()}
    graph = FileLineage({"generated_at": "2026-11-29", "consumers": [
        {"name": "Report", "reads": "AW.S.Invoice", "select_star": True, "tolerance": "strict"}],
        "edges": []})

    found = change_findings(base, head, RULES, [], graph, "")

    assert [(f.rule, f.element) for f in found] == [("I-01", "aw.s.invoice.total")]
    assert found[0].message.startswith("Total was dropped and is used downstream")
    assert change_findings(base, head, RULES, [], graph, "Justification: unused") == []


def test_an_annotation_is_left_out_for_a_file_the_change_removed():
    found = new_findings({}, {"models/x.yaml": with_column("due_date")}, RULES, [])

    assert report(found, {})["output"]["annotations"] == []
