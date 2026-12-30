"""Found by a fresh reading of the code: the past must stay as it was, and hidden details must stay hidden."""

import json

from app import db, why
from test_chat import ANSWERS, GOOD, finish, interviewed
from test_decisions import decide
from test_screening import RULES, TARGET, detail, make_job, work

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


def test_asking_for_a_person_in_words_offers_one(manager, visitor, model):
    _, chat = interviewed(manager, model)
    visitor.post(f"{chat}/start")
    model.wants_person, model.asked = True, (False, False)

    state = answer(visitor, chat, "I want to talk to a real person please")

    assert state["offer_person"] is True and state["status"] == "started"  # they still press the button themselves
    texts = [m["text"] for m in state["messages"]]
    assert "You can have a person instead of me" in texts[-2] and texts[-1] == texts[0]  # and the question is still there
    model.wants_person, model.asked = False, (False, True)
    assert answer(visitor, chat, "All right, I met my target.")["offer_person"] is False


def answer(visitor, chat, text):
    state = visitor.get(chat).json()
    return visitor.post(f"{chat}/answer", json={"text": text, "reply_to": state["messages"][-1]["id"]}).json()


def test_a_follow_up_about_hours_already_asked_is_not_replaced(model):
    """The main question of a rule asked only in the chat says the hours itself, so nothing is given away."""
    from app import chat as chat_module

    rule = {"text": "Can work 8 pm to 8 am, 6 nights a week", "main_question": "Can you work 8 pm to 8 am, 6 nights a week?"}
    found = {"question": "Can you confirm six nights every week?", "reason": "Not clear."}
    follow_up, dropped, replaced = chat_module._follow_up(model, found, rule, [(rule["main_question"], "12 hours ok")], 0, False)
    assert follow_up[0] == found["question"] and not dropped and not replaced
    assert chat_module.gives_away("Is that six nights?", "Works 6 nights", "Can you work 6 nights?", []) is None


def test_after_their_own_question_the_safe_follow_up_is_the_main_question(model):
    from app import chat as chat_module

    rule = {"text": "Has two years of night work", "main_question": "What night work have you done?"}
    found = {"question": "Was it two years?", "reason": "Not clear."}
    follow_up, _, replaced = chat_module._follow_up(model, found, rule, [("What night work have you done?", "Some. Is there a room?")], 0, True)
    assert follow_up[0] == "What night work have you done?" and replaced


def test_the_proof_of_an_answer_names_the_message_it_came_from(manager, visitor, model):
    seen, chat = interviewed(manager, model)
    finish(visitor, model, chat, ["pata nahi", "nahi", ANSWERS[2]], GOOD | {"R1": ("unclear", ""), "R2": ("not_met", "nahi")})

    found = detail(manager, seen["id"])
    said = {m["id"]: m["text"] for m in found["chat"]["messages"]}
    assert said[found["results"][1]["chat"]["message_id"]] == "nahi"


def test_wanting_a_person_on_the_last_question_never_ends_in_a_judgement(manager, visitor, model):
    seen, chat = interviewed(manager, model)
    visitor.post(f"{chat}/start")
    for text in ANSWERS[:2]:
        answer(visitor, chat, text)
    model.wants_person = True  # and they did answer as well
    for _ in range(2):
        state = answer(visitor, chat, "Yes, but I want to talk to a person.")
        assert state["status"] == "started" and state["offer_person"]
    calls = len(model.calls)
    answer(visitor, chat, "A person, please.")  # the third time it is taken as their choice, so no loop
    visitor.get(chat)
    assert len(model.calls) == calls + 1

    after = detail(manager, seen["id"])
    assert after["chat"]["status"] == "wants person" and after["suggestion"] is None
    assert "asked about a person" in [entry["action"] for entry in after["history"]]


def test_a_date_that_contradicts_an_unclear_cv_is_check_first(manager, visitor, model):
    """Found by a tester: the CV check was unclear, so another joining date went unnoticed and Scout suggested an offer."""
    seen, chat = interviewed(manager, model)
    model.differs, model.cv_lines = {"R2"}, {"R2": TARGET}
    finish(visitor, model, chat, ANSWERS, GOOD)

    after = detail(manager, seen["id"])

    assert after["results"][1]["differs"] and f'The CV says: "{TARGET}"' in after["results"][1]["chat"]["reason"]
    assert after["suggestion"]["choice"] == "check"


def test_a_cv_line_the_ai_made_up_is_never_shown(manager, visitor, model):
    seen, chat = interviewed(manager, model)
    model.differs, model.cv_lines = {"R2"}, {"R2": "Worked at a company that is not on the CV"}
    finish(visitor, model, chat, ANSWERS, GOOD)

    result = detail(manager, seen["id"])["results"][1]
    assert "not on the CV" not in result["chat"]["reason"] and "Compare them yourself" in result["chat"]["reason"]
    assert result["differs"]  # a person looks, rather than nobody


def test_a_contradicted_line_shows_hidden_details_in_words(manager, visitor, model):
    from app import chat as chat_module

    found = {"differs_from_cv": True, "cv_line": "Noor Store, [ADDRESS_1]. January 2024"}
    result = chat_module._against_cv({"reason": "Other date."}, found, "Noor Store, [ADDRESS_1]. January 2024 to now",
                                     {"markers": {"[ADDRESS_1]": "Indore"}})
    assert result["reason"] == 'Other date. The CV says: "Noor Store, (address hidden). January 2024"'
