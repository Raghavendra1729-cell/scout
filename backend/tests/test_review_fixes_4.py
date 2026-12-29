"""Fourth security review: typed words never rewrite Scout's own record, and a lone handle is hidden."""

from app import chat
from test_applicant_privacy import applied
from test_screening import detail, make_job, work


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

    assert "priyankaiyer" not in chat.mask(person, "Ask priyankaiyer.")[0]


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
