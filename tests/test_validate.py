import copy

import pytest
import yaml

from tools.validate import model_errors


def attribute(name="CustomerID"):
    return {
        "id": f"aw.sales.customer.{name.lower()}",
        "logical": {"name": name, "description": ""},
        "physical": {"name": name, "type": "int", "nullable": False},
        "classification": "unclassified",
    }


TABLE = {
    "id": "aw.sales.customer",
    "kind": "table",
    "logical": {"name": "Customer", "description": "A buyer."},
    "physical": {
        "platform": "sqlserver", "service": "local-sqlserver",
        "database": "AW", "schema": "Sales", "name": "Customer",
    },
    "owner": "sales-team",
    "subject_area": "Sales",
    "attributes": [attribute()],
    "keys": {"primary": ["CustomerID"], "unique": []},
    "indexes": [],
    "relationships": [],
}


def table(**changes):
    return {**copy.deepcopy(TABLE), **changes}


def view(depends_on):
    model = table(id="aw.sales.v_customer", kind="view", depends_on=depends_on, sql="SELECT 1")
    model["attributes"] = []
    model["keys"] = {"primary": [], "unique": []}
    return model


def files(**models):
    return {f"models/AW/Sales/{name}.yaml": yaml.safe_dump(m) for name, m in models.items()}


def only_error(found):
    errors = model_errors(found)
    assert len(errors) == 1, errors
    return errors[0]


def test_a_valid_table_and_view_have_no_errors():
    assert model_errors(files(c=table(), v=view(["aw.sales.customer"]))) == []


def test_unparseable_file_is_reported():
    assert "models/AW/Sales/bad.yaml" in only_error({"models/AW/Sales/bad.yaml": "a: ["})


@pytest.mark.parametrize("missing", ["owner", "logical", "attributes", "id"])
def test_missing_required_field_is_reported(missing):
    model = table()
    del model[missing]

    assert missing in only_error(files(c=model))


def test_misspelled_field_is_reported():
    assert "ownr" in only_error(files(c=table(ownr="x")))


def test_unknown_classification_is_reported():
    model = table()
    model["attributes"][0]["classification"] = "secret"

    assert "secret" in only_error(files(c=model))


def test_view_without_sql_is_reported():
    model = view([])
    del model["sql"]

    assert "sql" in only_error(files(v=model))


def test_same_id_in_two_files_is_reported():
    other = table(attributes=[])
    other["keys"] = {"primary": [], "unique": []}

    assert "aw.sales.customer" in only_error(files(a=table(), b=other))


@pytest.mark.parametrize("model", [
    table(relationships=[{
        "id": "aw.rel.x", "to": "aw.sales.gone", "columns": {"CustomerID": "CustomerID"},
        "cardinality": "many-to-one", "identifying": False,
    }]),
    view(["aw.sales.gone"]),
], ids=["relationship", "view"])
def test_reference_to_a_missing_object_is_reported(model):
    assert "aw.sales.gone" in only_error(files(c=model))


@pytest.mark.parametrize("path", ["models/AW/Sales/customer.yml", "models/notes.txt"])
def test_anything_else_under_models_is_reported(path):
    assert path in only_error({path: "a: 1"})


def test_document_that_is_not_a_mapping_is_reported():
    assert "models/AW/Sales/x.yaml" in only_error({"models/AW/Sales/x.yaml": "/etc/passwd"})
