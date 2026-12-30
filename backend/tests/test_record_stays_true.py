"""Found by a fresh reading of the code: the past must stay as it was, and hidden details must stay hidden."""

import json

from app import db, why
from test_chat import ANSWERS, GOOD, finish, interviewed
from test_decisions import decide
from test_screening import RULES, detail, make_job, work

LINE = "I am 34 years old and live at 12 Park Road, Pune, and closed 118% of my target."
HIDDEN_LINE = "I am [BIRTH_1] and live at [ADDRESS_1], and closed 118% of my target."


def record(database, seen):
    with db.connect(database["app"]) as connection:
        return [why.line(entry) for entry in why.entries(connection, seen["id"], seen["job_id"])]


def test_a_proof_line_never_shows_the_age_and_address_we_hid(manager, model, database):
    from files import lines, pdf

    model.personal = {"names": ["Meera Nair"], "addresses": ["12 Park Road, Pune"], "birth_or_age": ["34 years old"], "gender": []}
    model.answers = {"R1": ("met", HIDDEN_LINE)}
    job_id = make_job(manager)
    [added] = manager.post(f"/api/jobs/{job_id}/cvs", files=[("files", ("m.pdf", pdf(lines("Meera Nair", LINE))))]).json()["added"]
    work(manager)
    seen = detail(manager, added["id"])

    result = seen["results"][0]
    assert result["outcome"] == "met" and "closed 118% of my target" in result["quote"]
    assert result["quote"] in seen["cv_text"]  # so the page can mark it
    everything = json.dumps(seen) + " ".join(record(database, seen))
    assert "Park Road" not in everything and "34 years" not in everything


def test_ask_why_tells_the_suggestion_as_it_was_not_as_it_would_be_now(manager, visitor, model, database):
    before, chat = interviewed(manager, model)
    finish(visitor, model, chat, ANSWERS, GOOD)
    decide(manager, before["id"])

    model.instructions_in_cv = True  # a later check finds a trick in the CV
    manager.post(f"/api/jobs/{before['job_id']}/approve", json={"rules": [*RULES[:2], {"kind": "must", "text": "Something new"}], "base_version": 1})
    work(manager)

    [then] = [entry for entry in record(database, before) if "When Asha decided yes" in entry and "Scout suggested" in entry]
    assert "go ahead to an offer" in then
    [now] = [entry for entry in record(database, before) if "As it stands now" in entry and "Scout suggests" in entry]
    assert "check first" in now


def test_different_details_can_be_settled_so_that_check_first_can_end(manager, visitor, model):
    seen, chat = interviewed(manager, model)
    model.differs = {"R1"}
    finish(visitor, model, chat, ANSWERS, GOOD)
    after = detail(manager, seen["id"])
    assert after["suggestion"]["choice"] == "check"
    assert "different details" in after["suggestion"]["why"]

    response = manager.post(f"/api/candidates/{seen['id']}/resolve", json={
        "rule_id": after["results"][0]["rule_id"], "outcome": "met", "reason": "Same job, they gave the old name.", "seen": after["seen"]})

    assert response.status_code == 201
    after = detail(manager, seen["id"])
    assert after["suggestion"]["choice"] == "offer"
    assert "differ" not in after["suggestion"]["why"]  # it did differ: do not claim it never did
