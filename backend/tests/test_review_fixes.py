"""Findings from the security review of pieces 9 to 12."""

from app import chat, why
from test_applicant_privacy import BARE, applied
from test_advert import open_job, send_application
from test_ask import ask, rejected
from test_batch import listing
from test_decisions import decide
from test_screening import checked, detail, work


def test_a_name_cut_by_the_length_limit_of_an_entry_is_still_hidden(manager, model):
    seen = checked(manager)
    decide(manager, seen["id"], "no", "x" * 665 + " spoke with Meera Nair today")

    ask(manager, seen["id"])

    [shown] = model.shown("ask why")
    assert "Meer" not in shown


def test_ask_why_warns_when_the_record_holds_instructions_to_an_ai(manager, model):
    model.instructions_in_cv = True
    candidate_id = rejected(manager, model)
    model.why = {"recorded": True, "answer": "Decided no.", "used": ["decided no"]}

    assert "instructions" in ask(manager, candidate_id).json()["warning"]


def test_an_instruction_warning_is_kept_when_results_are_reused_for_another_applicant(manager, visitor, model):
    model.instructions_in_cv = True
    job_id, first = applied(manager, visitor, model)
    model.instructions_in_cv = False
    link = manager.get(f"/api/jobs/{job_id}").json()["advert"]["apply_path"].replace("/apply/", "/api/apply/")

    send_application(visitor, link, data=BARE, name="Someone Else")
    work(manager)

    second = max(listing(manager, job_id)["candidates"], key=lambda c: c["id"])
    assert any("instructions" in warning for warning in detail(manager, second["id"])["warnings"])


def test_a_kept_cv_line_is_hidden_again_before_it_goes_to_the_chat_ai():
    person = {"name": None, "applicant_name": "Priyanka Iyer", "applicant_contact": None, "markers": {}}

    said = chat.hidden_cv(person, {"outcome": "met", "hidden_quote": "Priyanka Iyer ran the shop"})

    assert "Priyanka" not in said["hidden_quote"]


def test_parts_of_the_typed_contact_are_hidden_on_their_own():
    person = {"name": None, "applicant_name": None, "applicant_contact": "insta @priyanka_i, telegram: pri99x",
              "markers": {}}

    hidden, _ = chat.mask(person, "Message @priyanka_i or pri99x.")

    assert "priyanka" not in hidden and "pri99x" not in hidden
