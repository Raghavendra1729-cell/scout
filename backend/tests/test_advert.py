"""The advert, the outreach message, the apply link and closing a job."""

from files import lines, pdf
from test_batch import listing
from test_screening import CV, RULES, TARGET, detail, job_of, make_job, rows, work

WORDS = {"advert": "Sales executive wanted.\nWhat you need: a met sales target.", "outreach": "Hello, we are hiring."}


def approve_words(manager, job_id, **changes):
    return manager.post(f"/api/jobs/{job_id}/advert/approve", json=WORDS | changes)


def open_job(manager):
    job_id = make_job(manager)
    assert approve_words(manager, job_id).status_code == 201
    return job_id, job_of(manager, job_id)["advert"]["apply_path"].replace("/apply/", "/api/apply/")


def send_application(visitor, link, data=CV, name="Meera Nair", contact="meera@example.com", file="cv.pdf"):
    return visitor.post(link, data={"name": name, "contact": contact}, files={"file": (file, data)})


def test_scout_drafts_the_advert_from_the_approved_rules_and_the_job_description(manager, model):
    job_id = make_job(manager)

    response = manager.post(f"/api/jobs/{job_id}/advert")

    assert response.status_code == 200 and response.json() == model.advert
    [shown] = model.shown("advert")
    assert all(rule["text"] in shown for rule in RULES)
    assert "Sell software" in shown  # the job description
    assert job_of(manager, job_id)["advert"] is None  # nothing is approved yet


DRIVER = "Bakery in Jaipur. Male drivers only, 6 am to 2 pm, Rs 18,000 a month. We want someone young with a clean look."


def driver_job(manager, model):
    """A job whose description mixes facts with unfair demands. Scout refuses three of them."""
    model.draft = {"rules": [{"kind": "must", "text": "Holds a driving licence", "question": "Which licence do you hold?"}],
                   "refused": [{"text": "Male drivers only", "why": "Sex."}, {"text": "young", "why": "Age."},
                               {"text": "clean look", "why": "Looks."}]}
    job_id = manager.post("/api/jobs", json={"title": "Delivery driver", "description": DRIVER}).json()["id"]
    drafted = manager.post(f"/api/jobs/{job_id}/draft", json={"answers": []}).json()["rules"]
    assert manager.post(f"/api/jobs/{job_id}/approve", json={"rules": drafted, "base_version": 0}).status_code == 201
    return job_id


def test_the_facts_for_the_advert_leave_out_what_was_refused(manager, model):
    job_id = driver_job(manager, model)

    manager.post(f"/api/jobs/{job_id}/advert")

    [shown] = model.shown("advert")
    for fact in ("Bakery in Jaipur", "6 am to 2 pm", "Rs 18,000 a month", "Holds a driving licence"):
        assert fact in shown
    for unfair in ("Male", "young", "clean look"):
        assert unfair not in shown


def test_an_advert_with_an_invented_number_or_a_refused_demand_is_written_again_from_the_rules_only(manager, model):
    job_id = driver_job(manager, model)
    plain = {"advert": "Delivery driver wanted.", "outreach": "Hello, we are hiring."}

    for bad in ("Pay is Rs 25,000 a month.", "We want someone with a clean look."):
        model.calls.clear()
        model.adverts = [plain | {"advert": bad}, plain]
        assert manager.post(f"/api/jobs/{job_id}/advert").json() == plain
        first, second = model.shown("advert")
        assert "Jaipur" in first and "Jaipur" not in second

    good = plain | {"advert": "A bakery in Jaipur. 6 am to 2 pm, Rs 18000 a month."}
    model.adverts = [good]
    assert manager.post(f"/api/jobs/{job_id}/advert").json() == good


def test_no_advert_before_the_rules_are_approved(manager):
    job_id = manager.post("/api/jobs", json={"title": "A", "description": "B job"}).json()["id"]

    assert manager.post(f"/api/jobs/{job_id}/advert").status_code == 409
    assert approve_words(manager, job_id).status_code == 409


def test_unfair_words_are_refused_from_scout_and_from_the_manager(manager, model, database):
    job_id = make_job(manager)

    response = approve_words(manager, job_id, advert="We want digital natives.")
    assert response.status_code == 422 and response.json()["refused"]
    assert approve_words(manager, job_id, outreach="Great if you have no family plans.").status_code == 422
    model.advert = {"advert": "Young and energetic people wanted.", "outreach": "Hi."}
    assert manager.post(f"/api/jobs/{job_id}/advert").status_code == 422
    assert len(rows(database, "select * from events where action = 'advert refused'")) == 3


def test_the_apply_page_shows_the_approved_advert_without_a_name(manager, visitor):
    job_id, link = open_job(manager)
    visitor.cookies.clear()

    page = visitor.get(link).json()

    assert page == {"title": page["title"], "advert": WORDS["advert"], "open": True}
    assert visitor.get("/api/apply/wrong").status_code == 404


def test_an_application_is_screened_like_an_upload(manager, visitor, model, database):
    job_id, link = open_job(manager)
    model.answers = {"R1": ("met", TARGET)}

    response = send_application(visitor, link, name="Meera N.", contact="+91 98765 43210")
    assert response.status_code == 201 and response.json() == {}
    work(manager)

    [candidate] = listing(manager, job_id)["candidates"]
    seen = detail(manager, candidate["id"])
    assert (candidate["name"], seen["applied_contact"], seen["results"][0]["outcome"]) == (
        "Meera N.", "+91 98765 43210", "met")
    assert "Meera" not in seen["hidden_text"]
    assert "applied" in [r["action"] for r in rows(database, "select action from events")]


def test_an_application_needs_a_name_contact_and_a_supported_file(manager, visitor):
    job_id, link = open_job(manager)

    assert send_application(visitor, link, name=" ").status_code == 422
    assert send_application(visitor, link, contact="").status_code == 422
    assert send_application(visitor, link, data=b"MZ", file="a.exe").status_code == 422
    assert listing(manager, job_id)["progress"]["total"] == 0


def test_a_closed_job_takes_no_applications(manager, visitor):
    job_id, link = open_job(manager)

    assert manager.post(f"/api/jobs/{job_id}/close", json={"closed": True}).status_code == 200

    assert visitor.get(link).json()["open"] is False
    assert send_application(visitor, link).status_code == 409
    assert job_of(manager, job_id)["closed"] is True
    manager.post(f"/api/jobs/{job_id}/close", json={"closed": False})
    assert send_application(visitor, link).status_code == 201


def test_before_the_advert_is_approved_the_link_is_not_open(manager, visitor):
    job_id = make_job(manager)

    assert job_of(manager, job_id)["advert"] is None and job_of(manager, job_id)["closed"] is False


def test_advert_actions_need_a_name(visitor):
    for path in ["/api/jobs/1/advert", "/api/jobs/1/advert/approve", "/api/jobs/1/close"]:
        assert visitor.post(path, json={}).status_code == 401


def test_the_applicant_is_told_when_their_file_could_not_be_read(manager, visitor):
    job_id, link = open_job(manager)

    response = send_application(visitor, link, data=b"not really a pdf at all", file="cv.pdf")

    assert response.status_code == 201 and response.json() == {"unreadable": True}
    [candidate] = listing(manager, job_id)["candidates"]
    assert candidate["status"] == "needs text"  # still saved, for the hiring team
