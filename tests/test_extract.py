import datetime

import pytest
import yaml

from tools.extract.build import (
    build_lineage, build_models, dump_yaml, logical_name, snake, type_text,
)
from tools.validate import model_errors


@pytest.mark.parametrize("name, expected", [
    ("BusinessEntityID", "business_entity_id"),
    ("vSalesPerson", "v_sales_person"),
    ("AWBuildVersion", "aw_build_version"),
    ("Database Version", "database_version"),
    ("AddressLine1", "address_line1"),
])
def test_snake(name, expected):
    assert snake(name) == expected


def test_logical_name_expands_id():
    assert logical_name("BusinessEntityID") == "Business Entity Identifier"


@pytest.mark.parametrize("column, expected", [
    (("nvarchar", 100, 0, 0), "nvarchar(50)"),
    (("varchar", -1, 0, 0), "varchar(max)"),
    (("decimal", 9, 19, 4), "decimal(19,4)"),
    (("int", 4, 10, 0), "int"),
])
def test_type_text(column, expected):
    assert type_text(*column) == expected


def column(name, **more):
    return {"name": name, "type": "int", "max_length": 4, "precision": 10, "scale": 0,
            "nullable": False, "description": None, **more}


def obj(name, columns, kind="table", **more):
    return {"schema": "Sales", "name": name, "kind": kind, "description": None, "sql": None,
            "columns": [column(c) for c in columns], "primary_key": [], "unique": [],
            "indexes": [], "foreign_keys": [], **more}


def fk(name, columns):
    return {"name": name, "to": ("Sales", "Address"), "columns": columns}


CATALOG = {
    "database": "AdventureWorks2019",
    "objects": [
        obj("Address", ["AddressID"], primary_key=["AddressID"], description="Street data."),
        obj("SalesOrderHeader", ["SalesOrderID", "BillToAddressID", "ShipToAddressID"],
            primary_key=["SalesOrderID"],
            foreign_keys=[fk("a", {"BillToAddressID": "AddressID"}),
                          fk("b", {"ShipToAddressID": "AddressID"})]),
        obj("AddressNote", ["AddressID"], primary_key=["AddressID"],
            foreign_keys=[fk("c", {"AddressID": "AddressID"})]),
        obj("vOrders", ["SalesOrderID"], kind="view",
            sql="CREATE VIEW Sales.vOrders AS  \r\nSELECT SalesOrderID \r\nFROM Sales.SalesOrderHeader\r\n"),
    ],
    "dependencies": [
        ("Sales", "vOrders", "Sales", "SalesOrderHeader"),
        ("Sales", "vOrders", "Sales", "SalesOrderHeader"),
        ("Sales", "vOrders", "dbo", "ufnNotAModel"),
    ],
}


@pytest.fixture
def models():
    return build_models(CATALOG, {"AdventureWorks2019.Sales.SalesOrderHeader": "Sales Order"})


def model(models, name):
    return models[f"models/AdventureWorks2019/Sales/{name}.yaml"]


def test_built_models_pass_the_validator(models):
    assert model_errors({path: dump_yaml(m) for path, m in models.items()}) == []


def test_table_identity_names_and_placeholders(models):
    order = model(models, "SalesOrderHeader")

    assert order["id"] == "aw2019.sales.sales_order_header"
    assert order["logical"]["name"] == "Sales Order"
    assert order["physical"]["service"] == "local-sqlserver"
    assert order["owner"] == "sales-team"
    assert order["attributes"][0]["id"] == "aw2019.sales.sales_order_header.sales_order_id"
    assert order["attributes"][0]["classification"] == "unclassified"
    assert model(models, "Address")["logical"]["description"] == "Street data."


def test_two_foreign_keys_to_one_table_get_distinct_ids(models):
    ids = [r["id"] for r in model(models, "SalesOrderHeader")["relationships"]]

    assert ids == [
        "aw2019.rel.sales_order_header__address__bill_to_address_id",
        "aw2019.rel.sales_order_header__address__ship_to_address_id",
    ]


def test_cardinality_and_identifying_follow_the_keys(models):
    note = model(models, "AddressNote")["relationships"][0]
    order = model(models, "SalesOrderHeader")["relationships"][0]

    assert (note["cardinality"], note["identifying"]) == ("one-to-one", True)
    assert (order["cardinality"], order["identifying"]) == ("many-to-one", False)


def test_view_depends_only_on_modelled_objects_and_keeps_readable_sql(models):
    view = model(models, "vOrders")

    assert view["depends_on"] == ["aw2019.sales.sales_order_header"]
    assert view["sql"].startswith("CREATE VIEW Sales.vOrders AS\nSELECT SalesOrderID\n")
    assert "sql: |" in dump_yaml(view)
    assert yaml.safe_load(dump_yaml(view)) == view


SYNTHETIC = {
    "edges": [{"from": "AdventureWorks2019.Sales.SalesOrderHeader",
               "to": "AdventureWorks2019.Sales.Address", "via": "etl"}],
    "consumers": [{"name": "Report", "reads": "AdventureWorks2019.Sales.Address",
                   "select_star": True, "tolerance": "strict", "owner": "bi"}],
}


def test_lineage_marks_what_is_real_and_what_is_synthetic():
    lineage = build_lineage([CATALOG], SYNTHETIC, datetime.date(2026, 11, 29))

    assert lineage["generated_at"] == "2026-11-29"
    assert lineage["edges"][0] == {
        "from": "AdventureWorks2019.Sales.SalesOrderHeader",
        "to": "AdventureWorks2019.Sales.vOrders",
        "source": "sys.sql_expression_dependencies", "synthetic": False,
    }
    assert len(lineage["edges"]) == 2
    assert lineage["edges"][1]["synthetic"] is True
    assert lineage["consumers"][0]["synthetic"] is True


def test_lineage_naming_an_unknown_object_is_refused():
    wrong = {"edges": [], "consumers": [{"name": "R", "reads": "AdventureWorks2019.Sales.Nope"}]}

    with pytest.raises(ValueError, match="Nope"):
        build_lineage([CATALOG], wrong, datetime.date(2026, 11, 29))


def test_lineage_naming_an_unknown_column_is_refused():
    wrong = {"consumers": [], "edges": [{
        "from": "AdventureWorks2019.Sales.SalesOrderHeader",
        "to": "AdventureWorks2019.Sales.Address",
        "columns": [["BillToAddressID", "NoSuchColumn"]],
    }]}

    with pytest.raises(ValueError, match="NoSuchColumn"):
        build_lineage([CATALOG], wrong, datetime.date(2026, 11, 29))
