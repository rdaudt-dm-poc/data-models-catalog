import pytest

from tools.diff_classify import Change
from tools.routing import MANAGED, labels, reviewers

PEOPLE = {"Alice": "da", "bob": "project"}


def change(kind):
    return Change(kind, "e", "o", "AW.S.Order", "models/x.yaml")


@pytest.mark.parametrize("author, expected", [
    ("bob", "origin:project"), ("alice", "origin:da"), ("stranger", None),
])
def test_origin_comes_from_the_people_file_ignoring_case(author, expected):
    add, _ = labels(author, PEOPLE, [], changed=False)
    assert add == ([expected] if expected else [])


@pytest.mark.parametrize("kinds, expected", [
    (["dropped"], ["change:breaking"]),
    (["added"], ["change:additive"]),
    (["object_added", "type_narrowed"], ["change:breaking", "change:additive"]),
    (["type_widened"], ["change:other"]),
    ([], ["change:other"]),  # a description or classification edit
])
def test_change_classes_follow_the_diff(kinds, expected):
    add, _ = labels("stranger", PEOPLE, [change(k) for k in kinds], changed=True)
    assert add == expected


def test_labels_that_no_longer_apply_are_removed():
    add, remove = labels("bob", PEOPLE, [change("added")], changed=True)
    assert set(add) | set(remove) == set(MANAGED)
    assert not set(add) & set(remove)


def test_a_change_without_model_files_has_no_change_class():
    add, remove = labels("bob", PEOPLE, [], changed=False)
    assert add == ["origin:project"]
    assert "change:breaking" in remove


# GitHub refuses a review request to the author.
@pytest.mark.parametrize("author, expected", [("bob", ["Alice"]), ("ALICE", [])])
def test_reviewers_are_the_data_architects_other_than_the_author(author, expected):
    assert reviewers(author, PEOPLE) == expected
