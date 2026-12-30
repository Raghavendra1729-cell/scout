import time

import pytest

from app.services import hide

NOTHING = {"names": [], "addresses": [], "birth_or_age": [], "gender": []}


def hidden(text, **found):
    return hide.hide(text, NOTHING | found)[0]


@pytest.mark.parametrize("secret", [
    "meera.nair@example.com",
    "+91 98450 12345",
    "98111 22233",
    "(080) 4123-4567",
    "linkedin.com/in/meera-nair",
    "https://meera.example.com/cv",
])
def test_contact_details_are_hidden_without_help(secret):
    assert secret not in hidden(f"Contact: {secret} today")


@pytest.mark.parametrize("keep", [
    "June 2022 to present", "2019 - 2022", "01/2019 - 03/2022", "Closed 118% of target",
    "Managed 1,200,000 in revenue", "B.Com, 2020", "ASP.NET and Node.js", "Female ward, Male ward",
])
def test_work_details_are_not_hidden(keep):
    assert hidden(keep) == keep


@pytest.mark.parametrize("line, secret", [
    ("Age: 31 years", "31"),
    ("I am 31 years old.", "31"),
    ("Date of birth: 3 April 1996", "April"),
    ("DOB - 03/04/1996", "1996"),
    ("Gender: Female", "Female"),
    ("Sex: M", " M"),
    ("Marital status: Married", "Married"),
    ("Address: 14 Lake View Road, Bengaluru", "Lake View"),
    ("Male", "Male"),
    ("Mrs. Nair", "Mrs"),
    ("She led her team", "She"),
])
def test_labelled_personal_lines_are_hidden_without_help(line, secret):
    assert secret not in hidden(line)


def test_what_the_ai_found_is_hidden_everywhere():
    text = "RAHUL VERMA\nFlat 7, Green Park,\nPune 411045\nLater Rahul updated HubSpot. Mr Verma."

    result = hidden(text, names=["Rahul Verma"], addresses=["Flat 7, Green Park, Pune 411045"])

    for secret in ("Rahul", "RAHUL", "Verma", "VERMA", "Green Park", "411045"):
        assert secret not in result
    assert "updated HubSpot" in result


def test_part_of_a_name_inside_another_word_is_left_alone():
    assert hidden("Ann ran annual planning", names=["Ann"]) == "[NAME_1] ran annual planning"


def test_a_suspiciously_long_find_is_ignored():
    line = "Sold accounting software to small businesses and closed 118% of target " * 3

    assert hidden(line, names=[line]) == line


def test_hidden_text_can_be_put_back():
    text = "RAHUL VERMA\nrahul@example.com\nRahul was top seller. He coached Verma's team."

    result, markers = hide.hide(text, NOTHING | {"names": ["Rahul Verma"]})

    assert result != text
    assert hide.restore(result, markers) == text


def test_the_same_value_gets_the_same_marker():
    assert hidden("a@x.com and a@x.com and b@x.com") == "[EMAIL_1] and [EMAIL_1] and [EMAIL_2]"


def test_swapping_name_and_gender_gives_identical_hidden_text():
    """The free half of the fairness test."""
    one = "Meera Nair\nGender: Female\nShe sold software."
    two = "Rahul Verma\nGender: Male\nHe sold software."

    assert hidden(one, names=["Meera Nair"]) == hidden(two, names=["Rahul Verma"])


def test_the_rest_of_a_line_is_hidden_when_only_part_of_it_was_found():
    text = "Address: Flat 7, 14 Lake View Road, Indiranagar"

    result, markers = hide.hide(text, NOTHING | {"addresses": ["Flat 7"]})

    assert "Lake View" not in result and "Indiranagar" not in result
    assert hide.restore(result, markers) == text


def test_a_bracket_typed_in_the_cv_does_not_stop_hiding():
    assert "Lake View" not in hidden("Address: [home] 14 Lake View Road")


HEADERS = [
    "x@example.com | 98111 22233 | {g} | 29 years",
    "x@example.com, 98111 22233, {g}, 29 yrs",
    "x@example.com • {g} • Pune",
    "98111 22233 {g}",
    "x@example.com | {g}",
    "{g} | 29 years",
    "x@example.com - {g} - 29 years old",
]


@pytest.mark.parametrize("line", HEADERS)
def test_gender_in_a_contact_line_is_hidden_so_both_genders_read_the_same(line):
    seen = {hidden(line.format(g=gender)) for gender in ("Male", "Female", "M", "F", "male", "FEMALE")}

    [only] = seen
    assert "[GENDER_1]" in only
    assert "29" not in only


@pytest.mark.parametrize("keep", [
    "Female ward | City Hospital | 2019 - 2022",
    "x@example.com | Female ward sister",
    "Staff nurse, male surgical ward, 12 years",
    "Wards covered: Male, Female, Paediatric",
    "Sizes stocked: S | M | L",
    "Staff Nurse | City Hospital | 12 years",
    "x@example.com | 12 years in sales",
])
def test_work_words_and_experience_in_such_lines_are_kept(keep):
    assert hidden(keep) == keep.replace("x@example.com", "[EMAIL_1]")


@pytest.mark.parametrize("line", [
    "Gender: Female | 29 years",
    "x@example.com | Gender: F | 29 years",
])
def test_age_beside_a_labelled_gender_is_hidden(line):
    assert "29" not in hidden(line)


def test_a_line_full_of_spaces_does_not_stall():
    started = time.time()

    hidden("x" + " " * 40_000 + "y")

    assert time.time() - started < 1
