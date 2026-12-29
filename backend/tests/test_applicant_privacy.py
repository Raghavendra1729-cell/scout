"""What an applicant types about themselves is hidden from the AI everywhere, even if the CV never says it."""

from files import lines, pdf
from test_advert import open_job, send_application
from test_batch import listing
from test_screening import TARGET, detail, work

# A CV that does not carry the name or contact typed into the form.
BARE = pdf(lines("Shop floor experience", "She closed 118% of the annual sales target in 2025 and",
                 "logged every deal in Salesforce."))
NAME, CONTACT = "Priyanka Iyer", "insta @priyanka_i"


def applied(manager, visitor, model, job_id=None, link=None):
    model.personal = {"names": [], "addresses": [], "birth_or_age": [], "gender": []}
    if link is None:
        job_id, link = open_job(manager)
    send_application(visitor, link, data=BARE, name=NAME, contact=CONTACT)
    work(manager)
    return job_id, listing(manager, job_id)["candidates"][-1]["id"]


def test_the_typed_name_and_contact_are_hidden_in_reasons_and_questions(manager, visitor, model):
    job_id, candidate_id = applied(manager, visitor, model)
    seen = detail(manager, candidate_id)["seen"]

    manager.post(f"/api/candidates/{candidate_id}/decision",
                 json={"choice": "no", "reason": f"Priyanka did not reply on {CONTACT}.", "seen": seen})
    manager.post(f"/api/candidates/{candidate_id}/ask", json={"question": f"Why not {NAME}?"})

    for shown in model.shown("check reason") + model.shown("ask why"):
        assert "Priyanka" not in shown and "@priyanka_i" not in shown


def test_the_typed_name_is_hidden_in_chat_answers(manager, visitor, model):
    from test_chat import RULES, say
    from test_screening import make_job
    from test_advert import approve_words, job_of

    job_id = make_job(manager, RULES)
    approve_words(manager, job_id)
    link = job_of(manager, job_id)["advert"]["apply_path"].replace("/apply/", "/api/apply/")
    _, candidate_id = applied(manager, visitor, model, job_id, link)
    chat_link = manager.post(f"/api/candidates/{candidate_id}/invite").json()["path"].replace("/chat/", "/api/chat/")
    visitor.post(f"{chat_link}/start")

    say(visitor, chat_link, f"I am {NAME}, write to {CONTACT}.")

    for shown in model.shown("follow up"):
        assert "Priyanka" not in shown and "@priyanka_i" not in shown


def test_a_second_applicant_with_the_same_cv_does_not_reuse_text_that_shows_their_name(manager, visitor, model):
    model.personal = {"names": [], "addresses": [], "birth_or_age": [], "gender": []}
    job_id, link = open_job(manager)
    data = pdf(lines("Meera Nair and Priyanka Iyer ran a shop.", "She closed 118% of the annual sales target in 2025 and"))
    send_application(visitor, link, data=data, name="Meera Nair")
    work(manager)
    manager.post(f"/api/jobs/{job_id}/approve", json={"rules": [{"kind": "must", "text": "Has run a shop"}], "base_version": 1})
    send_application(visitor, link, data=data, name=NAME)

    work(manager)

    newest = listing(manager, job_id)["candidates"]
    second = max(newest, key=lambda c: c["id"])
    assert "Priyanka" not in detail(manager, second["id"])["hidden_text"]
