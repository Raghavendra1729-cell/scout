import pytest

from app.services import quotes

TEXT = "Profile\nSold cloud accounting software\nsubscriptions to small\nbusinesses. Closed 118% of target."


def test_finds_an_exact_line():
    assert quotes.find("Closed 118% of target.", TEXT) == "Closed 118% of target."


def test_spacing_and_line_breaks_are_ignored_and_the_original_is_returned():
    assert quotes.find("Sold cloud accounting  software subscriptions to small businesses.", TEXT) == (
        "Sold cloud accounting software\nsubscriptions to small\nbusinesses."
    )


@pytest.mark.parametrize("invented", [
    "Closed 150% of target.",
    "Sold cloud software subscriptions",
    "closed 118% of target.",
    "Sold ... businesses",
    "",
    "118%",
])
def test_anything_not_really_there_is_not_found(invented):
    assert quotes.find(invented, TEXT) is None


CV = "Skills\nPython\nTally, GST filing; Excel\nDate of birth: [AGE_1]\nWorked at Joe\u2019s Garage 2019 \u2013 2022"


def test_quote_marks_and_dashes_may_be_written_another_way():
    assert quotes.find("Worked at Joe's Garage 2019 - 2022", CV) == "Worked at Joe\u2019s Garage 2019 \u2013 2022"


@pytest.mark.parametrize("word, line", [("Python", "Python"), ("Tally", "Tally, GST filing; Excel"), ("Excel.", "Tally, GST filing; Excel")])
def test_a_short_skill_in_a_list_is_proof_and_its_line_is_shown(word, line):
    assert quotes.find_in_cv(word, CV) == line


@pytest.mark.parametrize("word", ["Pyth", "Garage", "2019", "[AGE_1]", "Java", "", "."])
def test_a_short_piece_that_is_no_item_of_its_own_proves_nothing(word):
    assert quotes.find_in_cv(word, CV) is None
