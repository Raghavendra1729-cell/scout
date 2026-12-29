"""Ask why: answered only from the saved record, with the entries it used."""

import re

from test_decisions import decide
from test_screening import TARGET, checked, detail, rows


def ask(manager, candidate_id, question="Why was this person not moved forward?"):
    return manager.post(f"/api/candidates/{candidate_id}/ask", json={"question": question})


def rejected(manager, model):
    model.answers = {"R1": ("met", TARGET)}
    seen = checked(manager)
    decide(manager, seen["id"], "no", "Needs more experience.")
    return seen["id"]


def test_the_answer_points_to_the_entries_it_used(manager, model, database):
    candidate_id = rejected(manager, model)
    model.why = {"recorded": True, "answer": "Asha decided no: needs more experience.", "used": ["Needs more experience"]}

    answer = ask(manager, candidate_id).json()

    assert answer["recorded"] is True and answer["answer"].startswith("Asha decided no")
    [entry] = answer["entries"]
    assert "decided no" in entry["text"] and "Needs more experience." in entry["text"]
    [event] = rows(database, "select details from events where action = 'asked why'")
    assert event["details"]["question"] == "Why was this person not moved forward?"


def test_the_record_given_to_the_ai_holds_results_proof_and_chat_without_the_name(manager, model):
    candidate_id = rejected(manager, model)

    ask(manager, candidate_id)

    [shown] = model.shown("ask why")
    for part in ["Has met a sales target", "met", TARGET[:30], "Needs more experience.", "approved rules version 1"]:
        assert part in shown
    assert "Meera" not in shown


def test_without_a_cited_entry_the_answer_is_not_recorded(manager, model):
    candidate_id = rejected(manager, model)

    for reply in [{"recorded": False, "answer": "No idea.", "used": []},
                  {"recorded": True, "answer": "They asked for too much pay.", "used": []},
                  {"recorded": True, "answer": "Entry 999 says so.", "used": [999]}]:
        model.why = reply
        answer = ask(manager, candidate_id, "What salary did they ask for?").json()
        assert answer == {"recorded": False, "answer": "That is not recorded.", "entries": [], "warning": None}


def test_earlier_questions_are_not_treated_as_the_record(manager, model):
    candidate_id = rejected(manager, model)
    ask(manager, candidate_id, "Were they rude in the call?")

    ask(manager, candidate_id, "Anything else?")

    assert "rude" not in model.shown("ask why")[-1]


def test_if_the_ai_is_down_it_says_so(manager, model):
    candidate_id = rejected(manager, model)
    model.fail = "ask why"

    assert ask(manager, candidate_id).status_code == 503


def test_asking_needs_a_name_a_question_and_a_real_candidate(manager, visitor):
    assert ask(manager, 999).status_code == 404
    assert ask(manager, 999, "  ").status_code == 422
    visitor.cookies.clear()
    assert ask(visitor, 1).status_code == 401


def test_every_entry_says_when_it_happened_and_that_a_quoted_line_is_from_the_cv(manager, model):
    candidate_id = rejected(manager, model)

    ask(manager, candidate_id, "When was it decided, and which line in the CV?")

    [shown] = model.shown("ask why")
    entries = [line for line in shown.splitlines() if re.match(r"\d+\. ", line)]
    assert entries and all(re.match(r"\d+\. \d\d \w{3} \d{4}, \d\d:\d\d UTC: ", line) for line in entries)
    assert "Line quoted from the CV:" in shown
    assert "Asha decided no on rules version 1" in shown


def test_the_history_keeps_the_answer_that_was_given(manager, model):
    candidate_id = rejected(manager, model)
    model.why = {"recorded": True, "answer": "Asha decided no.", "used": ["Needs more experience"]}

    ask(manager, candidate_id)

    asked = detail(manager, candidate_id)["history"][-1]
    assert (asked["question"], asked["answer"]) == ("Why was this person not moved forward?", "Asha decided no.")
