"""Sixth security review: typed punctuation and denials cannot disturb or remove evidence."""

import pytest

from app import chat, hide


def person(name):
    return {"name": None, "applicant_name": name, "applicant_contact": None, "markers": {}}


@pytest.mark.parametrize("typed", ["Not met.", "No,", "No, I do not"])
def test_a_denial_typed_as_a_name_stays_readable(typed):
    said = "Not met. No, I do not have a licence."

    assert chat.mask(person(typed), said)[0] == said


def test_punctuation_inside_a_name_is_not_hidden_on_its_own():
    hidden, _ = chat.mask(person("\u00a7\u00a7\u00a7 Smith"), "one \u00a7\u00a7\u00a7 two, said Smith")

    assert "\u00a7\u00a7\u00a7 two" in hidden and "Smith" not in hidden
