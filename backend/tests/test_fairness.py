"""The checks done by code alone. The AI check for indirect wording is tested in test_intake."""

import pytest

from app.services import fairness


@pytest.mark.parametrize("text", [
    "Under 30", "Candidates under 30 only", "Must be below 35 years of age", "Aged 22-30",
    "Between 25 and 35 years old", "Maximum age 40", "Young and energetic", "We want young professionals",
    "Male preferred", "Female candidates only", "Preferably male", "Only women",
    "Digital native", "Native English speaker", "Must be a native Hindi speaker", "English mother tongue",
    "Recent graduate", "Unmarried candidates", "Christians only", "Must be good looking",
])
def test_unfair_wording_is_refused_with_a_plain_reason(text):
    why = fairness.code_check(text)

    assert why and len(why) > 20


@pytest.mark.parametrize("text", [
    "At least 18 years old", "Experience on a female surgical ward", "Cared for male patients",
    "Fluent written and spoken English", "Has built native mobile apps", "Has worked with young people",
    "Answers queries in under 30 minutes", "Kept costs under 30%", "Led a team of under 10 people",
    "At least 5 years of experience", "Between 2 and 5 years of experience", "Able to lift 20 kg",
    "Can supervise male and female wards",
])
def test_ordinary_job_rules_are_not_refused(text):
    assert fairness.code_check(text) is None


def test_look_alike_letters_do_not_get_wording_past_the_check():
    assert fairness.code_check("m\u0430le preferred")  # the "a" is Cyrillic


def test_units_written_with_greek_letters_are_fine():
    assert fairness.code_check("Can calculate doses in \u00b5g and \u03bcg") is None
