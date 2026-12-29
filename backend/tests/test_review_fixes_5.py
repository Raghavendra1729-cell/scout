"""Fifth security review: typed text cannot break ask why, and part of a name cannot hide "not"."""

from app import chat
from test_applicant_privacy import applied
from test_ask import ask


def test_punctuation_typed_as_a_name_does_not_break_ask_why(manager, visitor, model):
    from test_advert import open_job, send_application
    from test_screening import work

    job_id, link = open_job(manager)
    send_application(visitor, link, name="\u00a7\u00a7\u00a7", contact="a@b.com")
    work(manager)
    [candidate] = manager.get(f"/api/jobs/{job_id}/candidates").json()["candidates"]

    assert ask(manager, candidate["id"]).status_code == 200


def test_an_ordinary_word_inside_a_typed_name_stays_readable():
    person = {"name": None, "applicant_name": "Not Smith", "applicant_contact": None, "markers": {}}

    hidden, _ = chat.mask(person, "Smith has not met it. Not Smith agreed.")

    assert "has not met" in hidden and "Smith" not in hidden
