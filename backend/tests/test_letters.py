"""Offer and rejection drafts: only after a decision, only the manager's numbers, never sent by Scout."""

from test_decisions import decide
from test_screening import checked, detail, rows

BLANK = "__________"


def write(manager, candidate_id, **terms):
    return manager.post(f"/api/candidates/{candidate_id}/letter", json=terms)


def decided(manager, choice="yes", reason="Strong sales record."):
    seen = checked(manager)
    decide(manager, seen["id"], choice, reason)
    return seen["id"]


def test_no_draft_before_a_decision(manager):
    seen = checked(manager)

    response = write(manager, seen["id"])

    assert response.status_code == 409 and "Decide" in response.json()["detail"]


def test_an_offer_holds_only_what_the_manager_typed(manager, model):
    candidate_id = decided(manager)
    calls = len(model.calls)

    write(manager, candidate_id, salary="INR 30,000 a month")

    letter = detail(manager, candidate_id)["letter"]
    assert letter["kind"] == "offer" and "Meera Nair" in letter["text"]
    assert "Salary: INR 30,000 a month" in letter["text"]
    assert f"Start date: {BLANK}" in letter["text"] and f"Other terms: {BLANK}" in letter["text"]
    assert len(model.calls) == calls  # no AI, so nothing can be made up


def test_the_offer_names_the_company_the_manager_typed(manager):
    candidate_id = decided(manager)

    write(manager, candidate_id, company="  Lake View Foods ")

    assert "the position of Sales at Lake View Foods." in detail(manager, candidate_id)["letter"]["text"]


def test_with_no_company_typed_the_offer_shows_a_blank_like_the_other_terms(manager):
    candidate_id = decided(manager)

    write(manager, candidate_id, salary="30000", start_date="1 March", terms="None")

    letter = detail(manager, candidate_id)["letter"]
    assert f"the position of Sales at {BLANK}." in letter["text"]
    assert manager.post(f"/api/letters/{letter['id']}/approve").status_code == 409


def test_a_rejection_is_short_and_says_nothing_private(manager):
    candidate_id = decided(manager, "no", "Seemed lazy in the phone call.")

    write(manager, candidate_id, salary="ignored")

    letter = detail(manager, candidate_id)["letter"]
    assert letter["kind"] == "rejection" and len(letter["text"]) < 500
    for word in ["lazy", "phone", "ignored", "Salary", BLANK]:
        assert word not in letter["text"]


def test_the_manager_edits_approves_and_marks_it_sent(manager, database):
    candidate_id = decided(manager, "no")
    write(manager, candidate_id)
    letter_id = detail(manager, candidate_id)["letter"]["id"]

    assert manager.post(f"/api/letters/{letter_id}/sent").status_code == 409  # not approved yet
    assert manager.put(f"/api/letters/{letter_id}", json={"text": "Dear Meera, thank you."}).status_code == 200
    assert manager.post(f"/api/letters/{letter_id}/approve").status_code == 200
    assert manager.post(f"/api/letters/{letter_id}/sent").status_code == 200

    letter = detail(manager, candidate_id)["letter"]
    assert (letter["text"], letter["approved_by"], letter["sent_by"]) == ("Dear Meera, thank you.", "Asha", "Asha")
    assert manager.put(f"/api/letters/{letter_id}", json={"text": "Changed."}).status_code == 409
    actions = [r["action"] for r in rows(database, "select action from events order by id")]
    assert actions[-4:] == ["letter drafted", "letter edited", "letter approved", "letter marked as sent"]


def test_editing_after_approval_needs_approval_again(manager):
    candidate_id = decided(manager, "no")
    write(manager, candidate_id)
    letter_id = detail(manager, candidate_id)["letter"]["id"]
    manager.post(f"/api/letters/{letter_id}/approve")

    manager.put(f"/api/letters/{letter_id}", json={"text": "Dear Meera, new words."})

    assert detail(manager, candidate_id)["letter"]["approved_by"] is None
    assert manager.post(f"/api/letters/{letter_id}/sent").status_code == 409


def test_an_offer_with_blanks_cannot_be_approved(manager):
    candidate_id = decided(manager)
    write(manager, candidate_id)

    response = manager.post(f"/api/letters/{detail(manager, candidate_id)['letter']['id']}/approve")

    assert response.status_code == 409 and "blank" in response.json()["detail"]


def test_a_draft_that_no_longer_matches_the_decision_cannot_be_sent(manager):
    candidate_id = decided(manager, "yes")
    write(manager, candidate_id, salary="1", start_date="2", terms="3")
    letter_id = detail(manager, candidate_id)["letter"]["id"]
    manager.post(f"/api/letters/{letter_id}/approve")

    decide(manager, candidate_id, "no", "Position filled.")

    assert detail(manager, candidate_id)["letter"]["out_of_date"] is True
    assert manager.post(f"/api/letters/{letter_id}/sent").status_code == 409
    write(manager, candidate_id)
    assert detail(manager, candidate_id)["letter"]["kind"] == "rejection"


def test_letters_need_a_name(visitor):
    assert visitor.post("/api/candidates/1/letter", json={}).status_code == 401
    assert visitor.post("/api/letters/1/approve").status_code == 401


def test_the_record_says_who_asked_for_a_letter(manager, database):
    candidate_id = decided(manager)

    write(manager, candidate_id, salary="30,000 a month")

    [event] = rows(database, "select actor from events where action = 'letter drafted'")
    assert event["actor"] == "Asha"  # the person who typed the terms
