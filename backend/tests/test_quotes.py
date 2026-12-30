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
