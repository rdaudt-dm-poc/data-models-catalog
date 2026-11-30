import copy
from pathlib import Path

import pytest
import yaml

from tools.diff_classify import classify
from tools.erd import mermaid
from tools.impact import assess, justified, render, unjustified
from tools.lineage import FileLineage

ROOT = Path(__file__).parent.parent


def column(name, type_="int", nullable=False, ident=None):
    return {"id": ident or f"aw.s.order.{name.lower()}", "logical": {"name": name, "description": "x"},
            "physical": {"name": name, "type": type_, "nullable": nullable},
            "classification": "internal"}


def table(name="Order", columns=("OrderID", "Note"), **more):
    return {"id": f"aw.s.{name.lower()}", "kind": "table",
            "logical": {"name": name, "description": "x"},
            "physical": {"database": "AW", "schema": "S", "name": name, "platform": "p", "service": "s"},
            "owner": "t", "attributes": [column(c) if isinstance(c, str) else c for c in columns],
            "keys": {"primary": [], "unique": []}, "relationships": [], **more}


def models(*items):
    return {f"models/AW/S/{m['physical']['name']}.yaml": m for m in items}


def kinds(before, after):
    return [(c.kind, c.column) for c in classify(models(*before), models(*after))]


ORDER = table()


@pytest.mark.parametrize("after, expected", [
    (table(columns=("OrderID", "Note", "Extra")), [("added", "Extra")]),
    (table(columns=("OrderID",)), [("dropped", "Note")]),
    (table(columns=("OrderID", column("Remark", ident="aw.s.order.note"))), [("renamed", "Note")]),
    (table(columns=("OrderID", column("Note", "bigint"))), [("type_widened", "Note")]),
    (table(columns=("OrderID", column("Note", "smallint"))), [("type_narrowed", "Note")]),
    (table(columns=("OrderID", column("Note", nullable=True))), [("nullability_loosened", "Note")]),
    (table(keys={"primary": ["OrderID"], "unique": []}), [("key_changed", None)]),
    (ORDER, []),
], ids=["added", "dropped", "renamed", "widened", "narrowed", "loosened", "key", "same"])
def test_changes_are_classified_by_stable_id(after, expected):
    assert kinds([ORDER], [after]) == expected


@pytest.mark.parametrize("before, after, expected", [
    ("nvarchar(50)", "nvarchar(100)", "type_widened"),
    ("nvarchar(50)", "nvarchar(max)", "type_widened"),
    ("nvarchar(max)", "nvarchar(50)", "type_narrowed"),
    ("decimal(10,2)", "decimal(12,2)", "type_widened"),
    ("decimal(10,2)", "decimal(10,4)", "type_narrowed"),
    ("datetime", "date", "type_narrowed"),
])
def test_type_changes(before, after, expected):
    old = table(columns=(column("Note", before),))
    new = table(columns=(column("Note", after),))

    assert kinds([old], [new]) == [(expected, "Note")]


def test_nullability_tightening():
    old = table(columns=(column("Note", nullable=True),))
    new = table(columns=(column("Note"),))

    assert kinds([old], [new]) == [("nullability_tightened", "Note")]


def test_whole_objects_added_dropped_and_renamed():
    renamed = table()
    renamed["physical"] = {**renamed["physical"], "name": "Purchase"}

    assert kinds([], [ORDER]) == [("object_added", None)]
    assert kinds([ORDER], []) == [("object_dropped", None)]
    assert kinds([ORDER], [renamed]) == [("object_renamed", None)]


def test_a_changed_id_is_a_drop_and_an_add_with_a_warning():
    after = table(columns=("OrderID", column("Note", ident="aw.s.order.other")))
    changes = classify(models(ORDER), models(after))

    assert sorted(c.kind for c in changes) == ["added", "dropped"]
    assert any("ID changed" in c.warning for c in changes)


def view(name, sql):
    return table(name, columns=(), kind="view", sql=sql, depends_on=[])


def lineage(edges, consumers=()):
    return FileLineage({"generated_at": "2026-11-29", "edges": edges, "consumers": list(consumers)})


def edge(source, target, **more):
    return {"from": f"AW.S.{source}", "to": f"AW.S.{target}", "synthetic": False, **more}


REPORT = {"name": "Report", "reads": "AW.S.Fact", "select_star": True,
          "tolerance": "strict", "synthetic": True}

BASE = models(ORDER, view("vNotes", "SELECT o.Note FROM S.[Order] o"),
              view("vIds", "SELECT OrderID FROM S.[Order]"), table("Fact", columns=("Comment",)))
GRAPH = lineage(
    [edge("Order", "vNotes"), edge("Order", "vIds"),
     {**edge("Order", "Fact", columns=[["Note", "Comment"]]), "synthetic": True}],
    [REPORT])


def impact_of(after, graph=GRAPH, base=BASE):
    head = {**base, "models/AW/S/Order.yaml": after}
    return assess(classify(base, head), base, graph)


def test_a_drop_follows_the_column_to_views_tables_and_strict_consumers():
    [impact] = impact_of(table(columns=("OrderID",)))
    hits = {hit.name: hit.uses for hit in impact.hits}

    assert impact.rating == "breaking"
    assert hits == {"AW.S.vNotes": True, "AW.S.vIds": False, "AW.S.Fact": True, "Report": True}


def test_an_added_nullable_column_is_safe():
    [impact] = impact_of(table(columns=("OrderID", "Note", column("Extra", nullable=True))))

    assert (impact.rating, impact.hits) == ("safe", [])


def test_no_lineage_means_unknown_never_no_impact():
    [impact] = impact_of(table(columns=("OrderID",)), graph=lineage([]))

    assert impact.rating == "unknown"
    text = render([impact], lineage([]), "")
    assert "unknown" in text.lower()
    assert "no impact" not in text.lower()


def test_report_states_coverage_marks_synthetic_hits_and_hides_markup():
    base = models(table(columns=("OrderID", "Note", column("@someone`|<b>"))))
    head = models(table(columns=("OrderID",)))
    text = render(assess(classify(base, head), base, GRAPH), GRAPH, "erDiagram\n")

    assert "3 edges" in text and "1 synthetic" in text and "2026-11-29" in text
    assert "(synthetic)" in text
    assert "<b>" not in text and "`AW.S.Order.@someoneb`" in text
    assert "```mermaid" in text


@pytest.mark.parametrize("body, expected", [
    ("Justification: the column is unused.", True),
    ("intro\njustification:   agreed with finance\n", True),
    ("Justification:", False),
    ("<!-- Justification: example -->", False),
    ("This has no reason.", False),
    (None, False),
])
def test_justification_line(body, expected):
    assert justified(body) is expected


def test_only_breaking_changes_with_downstream_use_need_a_justification():
    dropped = impact_of(table(columns=("OrderID",)))
    added = impact_of(table(columns=("OrderID", "Note", "Extra")))

    assert [i.change.column for i in unjustified(dropped, "")] == ["Note"]
    assert unjustified(dropped, "Justification: agreed") == []
    assert unjustified(added, "") == []


def test_diagram_shows_changed_objects_and_marks_each_change():
    base = models(table(columns=("OrderID", column("Amount", "decimal(10,2)"))))
    head = models(table(columns=("OrderID", column("Amount", "decimal(12,2)"), "Extra")))
    text = mermaid(classify(base, head), base, head)

    assert text.startswith("erDiagram")
    assert "S_Order {" in text
    assert 'int Extra "added"' in text
    assert 'decimal(12_2) Amount "type widened"' in text


def real():
    return {p.relative_to(ROOT).as_posix(): yaml.safe_load(p.read_text(encoding="utf-8"))
            for p in (ROOT / "models").rglob("*.yaml")}


def scenario(path, change):
    base = real()
    head = copy.deepcopy(base)
    change(head[path])
    graph = FileLineage.from_file(ROOT / "lineage" / "lineage.json")
    return assess(classify(base, head), base, graph)


def attribute_named(model, name):
    return next(a for a in model["attributes"] if a["physical"]["name"] == name)


def test_demo_scenario_2_renaming_middle_name_reaches_views_and_dim_customer():
    def rename(model):
        attribute_named(model, "MiddleName")["physical"]["name"] = "SecondName"

    [impact] = scenario("models/AdventureWorks2019/Person/Person.yaml", rename)
    used = {hit.name: hit.synthetic for hit in impact.hits if hit.uses}

    assert used["AdventureWorks2019.Sales.vIndividualCustomer"] is False
    assert used["AdventureWorksDW2019.dbo.DimCustomer"] is True
    assert impact.rating in ("review", "breaking")


def test_demo_scenario_3_dropping_tracking_number_breaks_the_report():
    def drop(model):
        model["attributes"].remove(attribute_named(model, "CarrierTrackingNumber"))

    [impact] = scenario("models/AdventureWorks2019/Sales/SalesOrderDetail.yaml", drop)

    assert impact.rating == "breaking"
    assert "Sales Overview report" in [hit.name for hit in impact.hits]
