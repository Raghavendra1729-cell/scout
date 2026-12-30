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


def test_a_rule_reworded_after_the_chat_is_never_enough_for_an_offer(manager, visitor, model):
    """What they said, and what the manager settled, belongs to the old wording. The page must say so."""
    seen, chat = interviewed(manager, model)
    denial = "I never had a target to meet."
    finish(visitor, model, chat, [denial, *ANSWERS[1:]], GOOD | {"R1": ("not_met", denial)})
    rules = detail_rules(manager, seen["job_id"])
    rules[0]["text"] = "Has met a yearly sales target"

    manager.post(f"/api/jobs/{seen['job_id']}/approve", json={"rules": rules, "base_version": 1})
    work(manager)

    after = detail(manager, seen["id"])
    assert after["results"][0]["outcome"] == "met"  # the CV alone still says so
    assert after["suggestion"]["choice"] == "check"
    assert "changed after the chat" in after["suggestion"]["why"] and "yearly sales target" in after["suggestion"]["why"]


def detail_rules(manager, job_id):
    return [{"kind": r["kind"], "text": r["text"], "question": r["question"] or "", "ask": r["ask"]}
            for r in manager.get(f"/api/jobs/{job_id}").json()["versions"][0]["rules"]]


def test_a_religious_reason_is_never_a_plain_no(manager, visitor, model):
    seen, chat = interviewed(manager, model)
    sunday = "Not on Sundays, I am at church all day."
    finish(visitor, model, chat, [*ANSWERS[:2], sunday], GOOD | {"R3": ("not_met", sunday)})

    suggested = detail(manager, seen["id"])["suggestion"]

    assert suggested["choice"] == "check"
    assert "not met: Can work nights" in suggested["why"] and "Get advice" in suggested["why"]


def test_a_guessed_gender_is_taken_out_of_a_reason():
    from app import hide

    assert hide.neutral("Says she cannot work Sundays because of her church. I asked her.") == (
        "Says the candidate cannot work Sundays because of their church. I asked them.")
    assert hide.neutral("He has the licence.") == "The candidate has the licence."


def test_a_chat_of_vague_answers_still_ends(manager, visitor, model, database):
    from app import chat as chat_module

    seen, chat = interviewed(manager, model)
    model.follow_up = ("Can you tell me more?", "It was vague.")
    chat_module_cap, chat_module.MAX_IN_ONE_CHAT = chat_module.MAX_IN_ONE_CHAT, 3
    try:
        finish(visitor, model, chat, ["Hm."] * 6, {})  # 3 questions and 3 follow-ups, not 6
    finally:
        chat_module.MAX_IN_ONE_CHAT = chat_module_cap
    assert detail(manager, seen["id"])["chat"]["status"] == "assessed"
