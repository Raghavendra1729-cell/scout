"""Ask why: answered only from the saved record, with the entries it used."""

import re

from test_chat import ANSWERS, GOOD, RULES as CHAT_RULES, finish, interviewed
from test_decisions import decide
from test_screening import TARGET, checked, detail, make_job, rows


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


def record(manager, model, candidate_id):
    """The numbered entries the AI is given, without the numbers and the times."""
    ask(manager, candidate_id)
    return [line.split("UTC: ", 1)[1] for line in model.shown("ask why")[-1].splitlines() if "UTC: " in line]


def without_a_chat(manager, model):
    """The CV meets the target and says nothing of a CRM. Nights are asked only in the chat."""
    model.answers = {"R1": ("met", TARGET)}
    return checked(manager, make_job(manager, CHAT_RULES))["id"]


def test_a_rule_that_was_never_asked_is_in_the_record_and_so_is_that_no_chat_happened(manager, model):
    entries = record(manager, model, without_a_chat(manager, model))

    assert '"Can work nights" (must have) is not proven: never asked. It is asked only in the chat, so the CV was not checked for it.' in " ".join(entries)
    assert '"Has used a CRM" (must have) is not proven: unclear.' in " ".join(entries)
    assert not any('"Has met a sales target"' in entry and "not proven" in entry for entry in entries)
    assert any("No chat happened: the candidate was not invited to one." in entry for entry in entries)


def test_what_was_not_proven_when_it_was_decided_stays_in_the_record(manager, visitor, model):
    seen, chat = interviewed(manager, model)
    decide(manager, seen["id"], "yes", "Strong sales record.")
    before = [entry for entry in record(manager, model, seen["id"]) if entry.startswith("When Asha decided yes")]

    assert len(before) == 5  # the chat, the match score, the CRM, the good-to-have and nights
    assert any("The candidate was invited to chat and had not started" in entry for entry in before)
    assert any('"Can work nights" (must have) was not proven: never asked' in entry for entry in before)

    # The chat comes after the decision: now it is proven, but it was not then.
    finish(visitor, model, chat, ANSWERS, GOOD)
    manager.post(f"/api/candidates/{seen['id']}/assess")
    entries = record(manager, model, seen["id"])
    assert [entry for entry in entries if entry.startswith("When Asha decided yes")] == before
    now = [entry for entry in entries if entry.startswith("As it stands now")]
    assert not any("Can work nights" in entry for entry in now)
    assert any("The chat was finished and its answers were assessed." in entry for entry in now)


def test_when_everything_is_proven_the_record_says_so(manager, model):
    model.answers = {"R1": ("met", TARGET)}
    seen = checked(manager, make_job(manager, CHAT_RULES[:1]))

    assert any("every rule is met" in entry for entry in record(manager, model, seen["id"]))


def test_a_cv_that_could_not_be_read_proves_nothing(manager, model):
    seen = checked(manager, data=b"not a pdf")

    entries = record(manager, model, seen["id"])

    assert any("the CV is not checked, so no rule has a result" in entry for entry in entries)
    assert not any("every rule is met" in entry for entry in entries)


def test_wording_that_was_refused_is_in_the_record(manager, model):
    job_id = make_job(manager)
    manager.put(f"/api/jobs/{job_id}/rules", json={"rules": [{"kind": "must", "text": "Under 30"}]})
    seen = checked(manager, job_id)

    assert any("had wording refused as unfair: Under 30" in entry for entry in record(manager, model, seen["id"]))


def test_entry_numbers_are_left_out_of_the_answer_but_other_numbers_stay(manager, model):
    candidate_id = rejected(manager, model)
    model.why = {"recorded": True, "used": [1, 2],
                 "answer": "Asha decided no (2). The CV was checked first (1, 2), and shows two jobs (2019 to 2021)."}

    answer = ask(manager, candidate_id).json()

    assert answer["answer"] == "Asha decided no. The CV was checked first, and shows two jobs (2019 to 2021)."
    assert [entry["number"] for entry in answer["entries"]] == [1, 2]


def test_the_record_names_the_ai_model_and_what_was_hidden_from_it(manager, model):
    entries = record(manager, model, rejected(manager, model))

    [how] = [entry for entry in entries if entry.startswith("The AI model that judged the CV")]
    assert "fake/model:test, on rules version 1" in how
    hidden, _, absent = how.partition("Not found in this CV")
    assert "hidden from that AI: name" in hidden and "gender or marital status" in hidden
    assert "address" in absent and "address" not in hidden  # not in this CV, so it is not claimed to be hidden


def test_the_record_names_the_ai_model_that_assessed_the_chat(manager, visitor, model):
    seen, chat = interviewed(manager, model)
    finish(visitor, model, chat, ANSWERS, GOOD)

    assert "The AI model that assessed the chat answers was fake/model:test." in record(manager, model, seen["id"])
