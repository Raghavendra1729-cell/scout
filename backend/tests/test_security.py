"""Found by automated security reviews of the code, in the order they were found."""

import threading

import pytest

from app.services import answers, extract, hide, mask
from files import lines, pdf, word
from test_advert import send_application
from test_applicant_privacy import BARE, applied
from test_ask import ask, rejected
from test_batch import listing
from test_decisions import decide
from test_screening import checked, detail, make_job, work


# Findings from the security review of pieces 9 to 12.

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

    said = answers.hidden_cv(person, {"outcome": "met", "hidden_quote": "Priyanka Iyer ran the shop"})

    assert "Priyanka" not in said["hidden_quote"]


def test_parts_of_the_typed_contact_are_hidden_on_their_own():
    person = {"name": None, "applicant_name": None, "applicant_contact": "insta @priyanka_i, telegram: pri99x",
              "markers": {}}

    hidden, _ = mask.mask(person, "Message @priyanka_i or pri99x.")

    assert "priyanka" not in hidden and "pri99x" not in hidden


# Word files, several readers at once, contact pieces, warnings after a rules change.

def test_a_word_file_is_also_read_in_the_separate_process(monkeypatch):
    monkeypatch.setattr(extract, "SECONDS", 0.01)

    with pytest.raises(extract.Unreadable, match="too long or too much memory"):
        extract.read(word(paragraphs=["Meera Nair sold software to shops for four years."]), "cv.docx")


def test_a_very_long_word_file_is_still_refused_as_too_long():
    with pytest.raises(extract.Refused, match="too long"):
        extract.read(word(paragraphs=["word " * 3000] * 4), "cv.docx")


def test_only_two_files_are_read_at_once(monkeypatch):
    running, most = [], []

    def slow(*args, **kwargs):
        running.append(1)
        most.append(len(running))
        threading.Event().wait(0.05)
        running.pop()
        raise extract.subprocess.TimeoutExpired("reader", 1)

    monkeypatch.setattr(extract.subprocess, "run", slow)
    data = pdf(lines("Meera Nair"))

    def read():
        with pytest.raises(extract.Unreadable):
            extract.read(data, "cv.pdf")

    threads = [threading.Thread(target=read) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert max(most) == 2


def test_any_part_of_the_typed_contact_that_is_not_a_label_is_hidden():
    person = {"name": None, "applicant_name": None, "markers": {},
              "applicant_contact": "Telegram:priyankaiyer (skype=pri.iyer)"}

    hidden, _ = mask.mask(person, "I am priyankaiyer, or pri.iyer. Reach me on telegram.")

    assert "priyankaiyer" not in hidden and "pri.iyer" not in hidden
    assert "telegram" in hidden  # the name of a service is not personal


def test_the_instruction_warning_survives_when_only_kept_results_are_saved(manager, model):
    a, b = {"kind": "must", "text": "Has sold software"}, {"kind": "must", "text": "Has used a CRM"}
    job_id = make_job(manager, [a])
    model.instructions_in_cv = True
    manager.post(f"/api/jobs/{job_id}/cvs", files=[("files", ("cv.pdf", BARE))])
    work(manager)
    model.instructions_in_cv = False
    manager.post(f"/api/jobs/{job_id}/approve", json={"rules": [b], "base_version": 1})
    work(manager)

    # Both rules together again: every result is kept, the newest one from the check that was not flagged.
    manager.post(f"/api/jobs/{job_id}/approve", json={"rules": [a, b], "base_version": 2})
    work(manager)

    [candidate] = listing(manager, job_id)["candidates"]
    assert any("instructions" in warning for warning in detail(manager, candidate["id"])["warnings"])


# What an applicant types must not remove evidence, and no wait without a limit.

def person(contact=None, name=None):
    return {"name": None, "applicant_name": name, "applicant_contact": contact, "markers": {}}


@pytest.mark.parametrize("contact", ["not", "not unclear met yes no", "I have never used one"])
def test_ordinary_words_typed_as_a_contact_do_not_hide_evidence(contact):
    said = "Result: not met. I have never used one, so it is unclear. Yes or no?"

    assert mask.mask(person(contact), said)[0] == said


def test_an_outcome_word_typed_as_a_name_is_not_hidden():
    assert mask.mask(person(name="Not Met"), "The rule is not met.")[0] == "The rule is not met."


def test_a_handle_after_a_service_name_is_still_hidden():
    hidden, _ = mask.mask(person("Telegram:priyankaiyer"), "Ask priyankaiyer.")

    assert "priyankaiyer" not in hidden


def test_waiting_for_a_reader_has_a_limit_and_nothing_is_saved_as_unreadable(monkeypatch):
    monkeypatch.setattr(extract, "WAIT", 0.01)
    extract.AT_ONCE.acquire()
    extract.AT_ONCE.acquire()
    try:
        with pytest.raises(extract.Refused, match="busy"):
            extract.read(pdf(lines("Meera Nair")), "cv.pdf")
    finally:
        extract.AT_ONCE.release()
        extract.AT_ONCE.release()


# Typed words never rewrite Scout's own record, and a lone handle is hidden.

def test_what_an_applicant_types_cannot_change_rule_wording_or_outcomes_in_ask_why(manager, visitor, model):
    from test_advert import approve_words, job_of, send_application

    job_id = make_job(manager, [{"kind": "must", "text": "Has met a sales target"}])
    approve_words(manager, job_id)
    link = job_of(manager, job_id)["advert"]["apply_path"].replace("/apply/", "/api/apply/")
    model.personal = {"names": [], "addresses": [], "birth_or_age": [], "gender": []}
    send_application(visitor, link, name="Priyanka Iyer", contact="sales@target_met 9")
    send_application(visitor, link, name="Sales Target", contact="target")
    work(manager)

    for candidate in manager.get(f"/api/jobs/{job_id}/candidates").json()["candidates"]:
        manager.post(f"/api/candidates/{candidate['id']}/ask", json={"question": "Why?"})

    for shown in model.shown("ask why"):
        assert "Has met a sales target" in shown


def test_a_contact_that_is_one_handle_is_hidden():
    person = {"name": None, "applicant_name": None, "applicant_contact": "priyankaiyer", "markers": {}}

    assert "priyankaiyer" not in mask.mask(person, "Ask priyankaiyer.")[0]


def test_an_outcome_word_typed_as_a_name_does_not_hide_it_in_the_cv(manager, visitor, model):
    from test_advert import open_job, send_application
    from files import lines, pdf

    model.personal = {"names": [], "addresses": [], "birth_or_age": [], "gender": []}
    job_id, link = open_job(manager)
    send_application(visitor, link, data=pdf(lines("She has never met the sales target in any year that she has worked here, sadly.")),
                     name="Never Met", contact="a@b.com")
    work(manager)

    [candidate] = manager.get(f"/api/jobs/{job_id}/candidates").json()["candidates"]
    seen = detail(manager, candidate["id"])
    assert "never met the sales target" in seen["hidden_text"]


# Typed text cannot break ask why, and part of a name cannot hide "not".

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

    hidden, _ = mask.mask(person, "Smith has not met it. Not Smith agreed.")

    assert "has not met" in hidden and "Smith" not in hidden


# Typed punctuation and denials cannot disturb or remove evidence.

def typed_person(name):
    return {"name": None, "applicant_name": name, "applicant_contact": None, "markers": {}}


@pytest.mark.parametrize("typed", ["Not met.", "No,", "No, I do not"])
def test_a_denial_typed_as_a_name_stays_readable(typed):
    said = "Not met. No, I do not have a licence."

    assert mask.mask(typed_person(typed), said)[0] == said


def test_punctuation_inside_a_name_is_not_hidden_on_its_own():
    hidden, _ = mask.mask(typed_person("\u00a7\u00a7\u00a7 Smith"), "one \u00a7\u00a7\u00a7 two, said Smith")

    assert "\u00a7\u00a7\u00a7 two" in hidden and "Smith" not in hidden


@pytest.mark.parametrize("name, alone", [("Min-Jung Park", "Min-Jung"), ("Ian McDonald", "McDonald"),
                                         ("Sean O'Brien", "O'Brien")])
def test_a_name_with_capitals_inside_is_hidden_when_used_on_its_own(name, alone):
    hidden, _ = hide.hide(f"Later {alone} ran the team.", {"names": [name]})

    assert alone not in hidden
