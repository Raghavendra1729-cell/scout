"""The home screen's waiting list, the sample job, and trying the chat as a sample candidate."""

from app.models import db

from test_chat import ANSWERS, GOOD, finish, interviewed
from test_decisions import decide
from test_batch import listing
from test_screening import TARGET, checked, detail, job_of, make_job, rows, work


def waiting(manager):
    items = manager.get("/api/home").json()["waiting"]
    return [f"{item['who']}: {item['what']}" if item["who"] else item["what"] for item in items]


def next_steps(manager, job_id):
    return [(c["next"], c["next_is_yours"]) for c in listing(manager, job_id)["candidates"]]


ASKABLE = [{"kind": "must", "text": "Has met a sales target", "question": "Tell me about a target you met."},
           {"kind": "must", "text": "Has used a CRM", "question": "Which CRM have you used?"}]


def test_home_says_what_is_waiting_and_where(manager, visitor, model):
    seen, link = interviewed(manager, model)

    assert waiting(manager) == []  # invited: now it is the candidate's turn
    assert next_steps(manager, seen["job_id"]) == [("waiting for them to chat", False)]
    visitor.post(f"{link}/start")
    assert next_steps(manager, seen["job_id"]) == [("answering the chat now", False)]

    denial = "I never had a target to meet."
    finish(visitor, model, link, [denial, ANSWERS[1], ANSWERS[2]], GOOD | {"R1": ("not_met", denial)})
    assert waiting(manager) == ["Meera Nair: the CV and the chat differ"]


def test_someone_with_unclear_rules_who_never_chatted_is_to_be_invited(manager, model):
    model.answers = {"R1": ("met", TARGET)}  # the second rule stays unclear
    seen = checked(manager, make_job(manager, ASKABLE))

    assert waiting(manager) == ["Meera Nair: invite to chat"]
    assert next_steps(manager, seen["job_id"]) == [("invite to chat", True)]


def test_someone_with_interview_only_rules_is_to_be_invited(manager, model):
    model.answers = {"R1": ("met", TARGET)}
    nights = {"kind": "must", "text": "Can work nights", "question": "Can you work nights?", "ask": True}
    checked(manager, make_job(manager, [ASKABLE[0], nights]))

    assert waiting(manager) == ["Meera Nair: invite to chat"]


def test_with_nothing_unclear_or_nothing_to_ask_the_decision_is_next(manager, model):
    model.answers = {"R1": ("met", TARGET), "R2": ("met", "logged every deal in Salesforce.")}
    checked(manager, make_job(manager, ASKABLE))
    model.answers = {}
    checked(manager, make_job(manager, [{"kind": "must", "text": "Speaks Tamil"}]))  # unclear, but no question

    assert waiting(manager) == ["Meera Nair: ready for your decision"] * 2


def test_someone_who_failed_a_must_have_is_to_be_decided_and_can_still_be_invited(manager, model):
    model.answers = {"R1": ("not_met", TARGET)}  # the second rule is unclear, and there is a question for it
    seen = checked(manager, make_job(manager, ASKABLE))

    assert waiting(manager) == ["Meera Nair: ready for your decision"]
    assert manager.post(f"/api/candidates/{seen['id']}/invite").status_code == 201  # still the manager's choice


def test_a_missing_good_to_have_does_not_skip_the_chat(manager, model):
    model.answers = {"R1": ("met", TARGET), "R2": ("unclear", ""), "R3": ("not_met", TARGET)}
    checked(manager, make_job(manager, [*ASKABLE, {"kind": "good", "text": "Has sold software", "question": "Which?"}]))

    assert waiting(manager) == ["Meera Nair: invite to chat"]


def test_home_counts_the_cvs_of_each_job_and_how_many_are_done(manager):
    seen = checked(manager)
    empty = make_job(manager)
    jobs = lambda: {job["id"]: (job["cvs"], job["done"]) for job in manager.get("/api/home").json()["jobs"]}
    assert jobs() == {seen["job_id"]: (1, 0), empty: (0, 0)}

    decide(manager, seen["id"], "no", "No software sales.")
    assert jobs()[seen["job_id"]] == (1, 0)  # decided, but nobody told them yet
    manager.post(f"/api/candidates/{seen['id']}/letter", json={})
    letter = detail(manager, seen["id"])["letter"]["id"]
    manager.post(f"/api/letters/{letter}/approve")
    manager.post(f"/api/letters/{letter}/sent")

    assert jobs()[seen["job_id"]] == (1, 1)


def test_the_word_sample_stays_out_of_what_an_applicant_reads(manager, visitor):
    job_id = manager.post("/api/sample").json()["id"]
    work(manager)
    job = job_of(manager, job_id)
    assert manager.get("/api/home").json()["jobs"][0]["is_sample"] is True  # the manager is still told

    person = listing(manager, job_id)["candidates"][0]["id"]
    decide(manager, person, "yes", "Has led shifts.")
    manager.post(f"/api/candidates/{person}/letter", json={"company": "Corner Cafe Group"})
    chat = manager.post(f"/api/candidates/{person}/invite").json()["path"]
    read = [detail(manager, person)["letter"]["text"], job["advert"]["advert"], job["advert"]["outreach"],
            visitor.get(f"/api{job['advert']['apply_path']}").json()["title"], visitor.get(f"/api{chat}").json()["job_title"]]

    assert "position of Cafe shift supervisor at Corner Cafe Group" in read[0]
    assert not [text for text in read if "sample" in text.lower()]


def test_the_sample_scan_can_be_opened_so_its_text_can_be_typed(manager, visitor):
    answer = manager.get("/api/sample/scan")

    assert answer.status_code == 200 and answer.headers["content-type"] == "application/pdf"
    assert answer.content[:4] == b"%PDF" and len(answer.content) > 5000  # a picture of a page, not a blank
    assert visitor.get("/api/sample/scan").status_code == 401


def test_after_the_chat_what_is_still_unclear_is_for_the_manager_to_decide(manager, visitor, model):
    seen, link = interviewed(manager, model)

    finish(visitor, model, link, ANSWERS, GOOD | {"R2": ("unclear", "")})

    assert waiting(manager) == ["Meera Nair: ready for your decision"]


def test_home_follows_the_steps_after_a_decision(manager):
    seen = checked(manager)
    assert waiting(manager) == ["Meera Nair: ready for your decision"]

    decide(manager, seen["id"], "no", "No software sales.")
    assert waiting(manager) == ["Meera Nair: draft the rejection"]

    manager.post(f"/api/candidates/{seen['id']}/letter", json={})
    letter = detail(manager, seen["id"])["letter"]["id"]
    assert waiting(manager) == ["Meera Nair: approve and send the rejection"]

    manager.post(f"/api/letters/{letter}/approve")
    assert waiting(manager) == ["Meera Nair: send the rejection and mark it as sent"]
    manager.post(f"/api/letters/{letter}/sent")
    assert waiting(manager) == []
    assert next_steps(manager, seen["job_id"]) == [("rejection sent", False)]


def test_home_lists_unreadable_cvs_and_requests_for_a_person(manager, visitor, model):
    from files import pdf

    seen, link = interviewed(manager, model)
    visitor.post(f"{link}/person")
    manager.post(f"/api/jobs/{seen['job_id']}/cvs", files=[("files", ("scan.pdf", pdf([])))])

    assert waiting(manager) == ["Meera Nair: asked for a person", "scan.pdf: could not be read, paste its text"]


def test_the_sample_job_is_ready_to_click_and_checked_like_any_other(manager, database):
    job_id = manager.post("/api/sample").json()["id"]
    work(manager)

    job = job_of(manager, job_id)
    assert job["is_sample"] and job["versions"][0]["number"] == 1 and job["advert"]["apply_path"]
    progress = manager.get(f"/api/jobs/{job_id}/candidates").json()["progress"]
    assert (progress["total"], progress["checked"], progress["needs_text"]) == (5, 4, 1)
    assert manager.post("/api/sample").json()["id"] == job_id  # asking again opens the same one
    assert len(rows(database, "select * from jobs")) == 1


def test_resetting_the_sample_keeps_the_old_record_out_of_sight(manager, database):
    first = manager.post("/api/sample").json()["id"]
    with db.connect(database["app"]) as connection:
        connection.execute("update jobs set created_at = now() - interval '5 minutes'")

    second = manager.post("/api/sample/reset").json()["id"]

    assert second != first
    assert [j["id"] for j in manager.get("/api/home").json()["jobs"]] == [second]
    assert len(rows(database, "select * from jobs")) == 2  # nothing is deleted


def test_the_sample_cannot_be_reset_over_and_over(manager):
    manager.post("/api/sample")

    assert manager.post("/api/sample/reset").status_code == 429


def test_only_a_sample_chat_is_marked_as_a_test(manager, model, database):
    seen, _ = interviewed(manager, model)
    job_id = manager.post("/api/sample").json()["id"]
    work(manager)
    sample = manager.get(f"/api/jobs/{job_id}/candidates").json()["candidates"][0]
    manager.post(f"/api/candidates/{sample['id']}/invite")

    assert [r["is_test"] for r in rows(database, "select is_test from interviews order by id")] == [False, True]
    assert detail(manager, sample["id"])["is_sample"] is True and detail(manager, seen["id"])["is_sample"] is False


def test_the_sample_needs_a_name(visitor):
    assert visitor.post("/api/sample").status_code == 401
    assert visitor.post("/api/sample/reset").status_code == 401


def test_the_sample_scan_is_reported_as_a_scan_not_as_a_broken_file(manager):
    job_id = manager.post("/api/sample").json()["id"]

    [scan] = [c for c in listing(manager, job_id)["candidates"] if c["file_name"] == "scanned-cv.pdf"]

    assert "may be a scan" in detail(manager, scan["id"])["error"]


def test_a_no_after_a_sent_offer_still_needs_a_rejection(manager):
    seen = checked(manager)
    decide(manager, seen["id"], "yes", "Strong sales record.")
    manager.post(f"/api/candidates/{seen['id']}/letter", json={"company": "Lake View", "salary": "30,000", "start_date": "1 March",
                                                              "terms": "None"})
    letter = detail(manager, seen["id"])["letter"]["id"]
    manager.post(f"/api/letters/{letter}/approve")
    manager.post(f"/api/letters/{letter}/sent")

    decide(manager, seen["id"], "no", "The reference did not check out.")

    assert waiting(manager) == ["Meera Nair: draft the rejection"]
