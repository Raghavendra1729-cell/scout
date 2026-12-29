"""The home screen's waiting list, the sample job, and trying the chat as a sample candidate."""

from test_chat import ANSWERS, GOOD, finish, interviewed
from test_decisions import decide
from test_screening import checked, detail, job_of, make_job, rows, work


def waiting(manager):
    return [item["what"] for item in manager.get("/api/home").json()["waiting"]]


def test_home_says_what_is_waiting_and_where(manager, visitor, model):
    seen, link = interviewed(manager, model)

    [item] = [i for i in manager.get("/api/home").json()["waiting"] if i["candidate_id"] == seen["id"]]
    assert item["what"] == "Meera Nair: ready for your decision"

    denial = "I never had a target to meet."
    finish(visitor, model, link, [denial, ANSWERS[1], ANSWERS[2]], GOOD | {"R1": ("not_met", denial)})
    assert waiting(manager) == ["Meera Nair: the CV and the chat differ"]


def test_home_follows_the_steps_after_a_decision(manager):
    seen = checked(manager)
    assert waiting(manager) == ["Meera Nair: ready for your decision"]

    decide(manager, seen["id"], "no", "No software sales.")
    assert waiting(manager) == ["Meera Nair: draft the rejection"]

    manager.post(f"/api/candidates/{seen['id']}/letter", json={})
    letter = detail(manager, seen["id"])["letter"]["id"]
    assert waiting(manager) == ["Meera Nair: approve and send the rejection"]

    manager.post(f"/api/letters/{letter}/approve")
    manager.post(f"/api/letters/{letter}/sent")
    assert waiting(manager) == []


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
    with __import__("app").db.connect(database["app"]) as connection:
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
