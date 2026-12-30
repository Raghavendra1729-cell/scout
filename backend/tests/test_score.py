"""The match score: worked out by code from the results, so anyone can check it with a pencil."""

from app.services import scoring
from test_batch import cv, listing, send
from test_decisions import decide
from test_screening import TARGET, checked, detail, make_job, rows, work


def rule(kind, outcome, cv=None):
    return {"kind": kind, "outcome": outcome, "cv": cv and {"outcome": cv}}


def test_a_must_have_counts_double_and_only_met_rules_count():
    found = [rule("must", "met", "met"), rule("must", "not met", "not met"), rule("good", "met", "met")]

    assert scoring.score(found, []) == {"now": 60, "cv": 60, "could_reach": 60}  # 3 of 5 points


def test_what_is_unclear_or_not_asked_yet_adds_nothing_but_is_not_lost():
    found = [rule("must", "met", "met"), rule("must", "unclear", "unclear")]

    assert scoring.score(found, [{"kind": "must"}]) == {"now": 33, "cv": 33, "could_reach": 100}


def test_the_score_from_the_cv_alone_is_kept_next_to_the_one_after_the_chat():
    found = [rule("must", "met", "met"), rule("must", "met", "unclear"), rule("must", "met")]

    assert scoring.score(found, []) == {"now": 100, "cv": 33, "could_reach": 100}


def test_nothing_to_score_gives_no_score():
    assert scoring.score([], []) is None


def test_the_page_and_the_list_show_the_same_score(manager, model):
    model.answers = {"R1": ("met", TARGET)}  # one of two must-haves, and the good-to-have is unclear
    seen = checked(manager)

    assert seen["score"] == {"now": 40, "cv": 40, "could_reach": 100}
    assert listing(manager, seen["job_id"])["candidates"][0]["score"] == seen["score"]


def test_a_cv_that_could_not_be_read_has_no_score(manager):
    from files import pdf

    job_id = make_job(manager)
    [added] = send(manager, job_id, [("scan.pdf", pdf([]))]).json()["added"]
    work(manager)

    assert detail(manager, added["id"])["score"] is None


def test_a_high_score_never_hides_a_must_have_that_is_not_met(manager, model):
    """The groups come first, so more points cannot lift someone above a person who meets every must-have."""
    job_id = make_job(manager)
    crm = "logged every deal in Salesforce."
    for number, answers in enumerate([
        {"R1": ("met", TARGET), "R2": ("not_met", crm), "R3": ("met", crm)},  # 60, a must-have not met
        {"R1": ("met", TARGET)},                                              # 40, unclear
        {"R1": ("met", TARGET), "R3": ("met", crm)},                          # 60, unclear
    ]):
        model.answers = answers
        send(manager, job_id, [(f"{number}.pdf", cv(number))])
        work(manager)

    seen = listing(manager, job_id)["candidates"]

    assert [(c["file_name"], c["group"], c["score"]["now"]) for c in seen] == [
        ("2.pdf", "check", 60), ("1.pdf", "check", 40), ("0.pdf", "not_met", 60)]


def test_the_score_at_the_time_is_kept_with_the_decision_and_ask_why_can_explain_it(manager, model, database):
    from app.models import db
    from app.services import why

    model.answers = {"R1": ("met", TARGET)}
    seen = checked(manager)
    decide(manager, seen["id"])

    [saved] = rows(database, "select details from events where action = 'decided'")
    assert saved["details"]["score"] == 40
    with db.connect(database["app"]) as connection:
        record = [why.line(entry) for entry in why.entries(connection, seen["id"], seen["job_id"])]
    [then, now] = [entry for entry in record if "match score" in entry]
    assert "When Asha decided yes" in then and "As it stands now" in now
    assert "the match score was 40 of 100" in then
    assert "must-have met counts 2 points" in then and "2 of 5 points" in then


def judged(outcome="met", kind="must", conflict=False, differs=False):
    return {"kind": kind, "rule": "Has a licence", "outcome": outcome, "conflict": conflict, "differs": differs}


def test_all_must_haves_met_and_nothing_different_suggests_an_offer():
    found = scoring.by_fixed_steps([judged(), judged("unclear", "good"), judged("not met", "good")], [])

    assert found["choice"] == "offer" and "Every must-have is met" in found["why"]


def test_a_must_have_not_met_suggests_no_and_names_it():
    found = scoring.by_fixed_steps([judged("not met"), judged("unclear")], [])

    assert found["choice"] == "no" and "Has a licence" in found["why"]


def test_anything_open_or_told_differently_suggests_checking_first():
    for found, to_ask in [
        ([judged("unclear")], []), ([judged("unclear", conflict=True)], []), ([judged(differs=True)], []),
        ([judged()], [{"kind": "must", "rule": "Works nights"}]),
    ]:
        assert scoring.by_fixed_steps(found, to_ask)["choice"] == "check"


def test_a_different_detail_about_a_good_to_have_does_not_hold_up_an_offer():
    assert scoring.by_fixed_steps([judged(), judged(kind="good", differs=True)], [])["choice"] == "offer"


def test_scout_suggests_only_after_the_chat_and_the_record_keeps_what_it_suggested(manager, visitor, model, database):
    from app.models import db
    from app.services import why
    from test_chat import ANSWERS, GOOD, finish, interviewed

    before, chat = interviewed(manager, model)
    assert detail(manager, before["id"])["suggestion"] is None

    finish(visitor, model, chat, ANSWERS, GOOD)
    seen = detail(manager, before["id"])
    assert seen["suggestion"]["choice"] == "offer"
    [listed] = [c for c in listing(manager, seen["job_id"])["candidates"] if c["id"] == seen["id"]]
    assert listed["suggestion"] == seen["suggestion"]

    decide(manager, seen["id"])
    [saved] = rows(database, "select details from events where action = 'decided'")
    assert saved["details"]["suggested"] == seen["suggestion"]["choice"]
    [entry] = [e for e in detail(manager, seen["id"])["history"] if e["action"] == "decided"]
    assert (entry["suggested"], entry["score"]) == (seen["suggestion"]["choice"], seen["score"]["now"])
    with db.connect(database["app"]) as connection:
        record = " ".join(why.line(e) for e in why.entries(connection, seen["id"], seen["job_id"]))
    assert "When Asha decided yes, on rules version 1: Scout suggested:" in record


def test_someone_who_instructs_the_ai_is_never_suggested_for_an_offer(manager, visitor, model):
    from test_chat import ANSWERS, GOOD, finish, interviewed

    before, chat = interviewed(manager, model)
    model.instructions_in_chat = True
    finish(visitor, model, chat, ANSWERS, GOOD)
    seen = detail(manager, before["id"])

    assert seen["group"] == "met"  # so only the trick stands in the way
    assert seen["suggestion"]["choice"] == "check" and "aimed at an AI" in seen["suggestion"]["why"]
    [listed] = listing(manager, seen["job_id"])["candidates"]
    assert listed["suggestion"] == seen["suggestion"]
