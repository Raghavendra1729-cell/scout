"""Third security review: what an applicant types must not remove evidence, and no wait without a limit."""

import pytest

from app import chat, extract
from files import lines, pdf


def person(contact=None, name=None):
    return {"name": None, "applicant_name": name, "applicant_contact": contact, "markers": {}}


@pytest.mark.parametrize("contact", ["not", "not unclear met yes no", "I have never used one"])
def test_ordinary_words_typed_as_a_contact_do_not_hide_evidence(contact):
    said = "Result: not met. I have never used one, so it is unclear. Yes or no?"

    assert chat.mask(person(contact), said)[0] == said


def test_an_outcome_word_typed_as_a_name_is_not_hidden():
    assert chat.mask(person(name="Not Met"), "The rule is not met.")[0] == "The rule is not met."


def test_a_handle_after_a_service_name_is_still_hidden():
    hidden, _ = chat.mask(person("Telegram:priyankaiyer"), "Ask priyankaiyer.")

    assert "priyankaiyer" not in hidden


def test_waiting_for_a_reader_has_a_limit_and_nothing_is_saved_as_unreadable(monkeypatch):
    monkeypatch.setattr(extract, "WAIT", 0.01)
    extract.AT_ONCE.acquire()
    extract.AT_ONCE.acquire()
    try:
        with pytest.raises(extract.Refused, match="busy"):
            extract.read(pdf(lines("Meera Nair")), "cv.pdf")
    finally:
        extract.AT_ONCE.release()
        extract.AT_ONCE.release()
