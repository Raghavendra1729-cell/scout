"""A follow-up must not tell the candidate what the right answer is; a candidate's question is not an answer."""

import pytest

from app.services import chat, follow_ups
from test_chat import RULES, interviewed, say, scout_said
from test_screening import detail, rows

RULE = "Has supervised a warehouse team for at least 2 years"
MAIN = "Tell me about any team you have led."


@pytest.mark.parametrize("question", [
    "Have you supervised a warehouse team for two years or more?",
    "Was that for 2 years?",
    "Did you supervise anyone there?",
    "Was it in a warehouse?",
    "Have you done it for at least a year?",
])
def test_a_follow_up_that_gives_away_the_answer_is_noticed(question):
    assert follow_ups.gives_away(question, RULE, MAIN, ["A bit, here and there."])


@pytest.mark.parametrize("question, said", [
    ("Can you tell me more about the team you led?", []),                # words already in the approved question
    ("You mentioned the warehouse. What did you do there?", ["I was in a warehouse."]),
    ("What did you do in those 8 months?", ["About 8 months."]),
    ("Which one was that?", []),
])
def test_words_and_numbers_already_said_may_be_repeated(question, said):
    assert follow_ups.gives_away(question, RULE, MAIN, said) is None


def test_a_leaking_follow_up_is_replaced_by_a_safe_one(manager, visitor, model, database):
    model.follow_up = ("Have you met a sales target of 100% or more?", "Vague.")
    seen, link = interviewed(manager, model)
    visitor.post(f"{link}/start")

    say(visitor, link, "A bit.")
    say(visitor, link, "Sometimes.")

    said = scout_said(visitor.get(link).json())
    assert said[1:] == list(follow_ups.SAFE)
    [first, _] = rows(database, "select details, why from events where action = 'follow-up replaced' order by id")
    assert first["details"]["question"] == model.follow_up[0]


@pytest.mark.parametrize("asked", ["What is the salary?", "Kya salary milegi"])
def test_a_question_back_is_answered_politely_and_the_same_question_asked_again(manager, visitor, model, database, asked):
    seen, link = interviewed(manager, model)
    visitor.post(f"{link}/start")
    model.asked = (True, False)

    say(visitor, link, asked)

    assert scout_said(visitor.get(link).json()) == [RULES[0]["question"], chat.NOTE, RULES[0]["question"]]
    [event] = rows(database, "select why from events where action = 'candidate asked a question'")
    assert event["why"] == asked


def test_an_answer_with_a_question_in_it_is_told_and_moves_on(manager, visitor, model):
    seen, link = interviewed(manager, model)
    visitor.post(f"{link}/start")
    model.asked = (True, True)

    say(visitor, link, "I closed 120%. When would I start?")

    assert scout_said(visitor.get(link).json()) == [RULES[0]["question"], chat.NOTE, RULES[1]["question"]]


def test_asking_again_and_again_does_not_trap_the_chat(manager, visitor, model):
    seen, link = interviewed(manager, model)
    visitor.post(f"{link}/start")
    model.asked = (True, False)

    for _ in range(3):
        say(visitor, link, "What is the salary?")

    assert scout_said(visitor.get(link).json())[-1] == RULES[1]["question"]


def test_a_question_is_noticed_when_the_ai_fails(manager, visitor, model):
    seen, link = interviewed(manager, model)
    visitor.post(f"{link}/start")
    model.fail = "follow up"

    say(visitor, link, "What is the salary?")

    assert scout_said(visitor.get(link).json())[1] == chat.NOTE


def test_the_manager_sees_what_the_candidate_asked_without_opening_the_chat(manager, visitor, model):
    seen, chat = interviewed(manager, model)
    visitor.post(f"{chat}/start")
    model.asked = (True, False)
    say(visitor, chat, "Salary kitni hai?")
    say(visitor, chat, "Salary kitni hai?")  # asked twice, shown once
    model.asked = (True, True)
    say(visitor, chat, "I met 120%. Is Sunday off?")

    assert detail(manager, seen["id"])["asked"] == ["Salary kitni hai?", "I met 120%. Is Sunday off?"]


def test_nobody_asked_anything(manager, model):
    assert interviewed(manager, model)[0]["asked"] == []
