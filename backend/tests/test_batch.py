"""Many CVs: the queue, the worker, groups, pasted text, new rule versions and restarts."""

import threading
import time

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import db, screen, worker

from files import lines, pdf
from test_screening import RULES, TARGET, detail, make_job, rows, upload, work


def cv(number):
    return pdf(lines(f"Candidate number {number}",
                     "She closed 118% of the annual sales target in 2025 and",
                     "logged every deal in Salesforce."))


def send(manager, job_id, files):
    return manager.post(f"/api/jobs/{job_id}/cvs", files=[("files", file) for file in files])


def listing(manager, job_id):
    return manager.get(f"/api/jobs/{job_id}/candidates").json()


def test_many_cvs_are_accepted_at_once_and_checked_afterwards(manager, model):
    job_id = make_job(manager)

    response = send(manager, job_id, [(f"{i}.pdf", cv(i)) for i in range(5)])

    assert len(response.json()["added"]) == 5 and model.calls[1:] == []
    assert listing(manager, job_id)["progress"] == {"total": 5, "checked": 0, "pending": 5, "needs_text": 0, "failed": 0}
    work(manager)
    assert listing(manager, job_id)["progress"]["checked"] == 5


def test_one_bad_file_does_not_stop_the_others(manager):
    job_id = make_job(manager)

    answer = send(manager, job_id, [("good.pdf", cv(1)), ("virus.exe", b"MZ")]).json()

    assert [a["file_name"] for a in answer["added"]] == ["good.pdf"]
    assert answer["refused"][0]["file_name"] == "virus.exe" and "PDF" in answer["refused"][0]["why"]


def test_more_than_30_at_once_is_refused(manager, database):
    response = send(manager, make_job(manager), [(f"{i}.txt", b"x") for i in range(31)])

    assert response.status_code == 422 and "30" in response.json()["detail"]
    assert rows(database, "select * from candidates") == []


def test_three_groups_ordered_by_good_to_haves(manager, model):
    job_id = make_job(manager)
    good = ("met", "logged every deal in Salesforce.")
    yes, no = ("met", TARGET), ("not_met", TARGET)
    for number, answers in enumerate([
        {"R1": no, "R2": yes},                  # a must-have not met
        {"R1": yes},                            # a must-have unclear
        {"R1": yes, "R2": yes},                 # all met
        {"R1": yes, "R2": yes, "R3": good},     # all met, and a good-to-have
    ]):
        model.answers = answers
        send(manager, job_id, [(f"{number}.pdf", cv(number))])
        work(manager)

    seen = listing(manager, job_id)["candidates"]

    assert [(c["file_name"], c["group"], c["good_met"]) for c in seen] == [
        ("3.pdf", "met", 1), ("2.pdf", "met", 0), ("1.pdf", "check", 0), ("0.pdf", "not_met", 0)]


def test_the_same_cv_twice_in_one_batch_is_judged_once(manager, model):
    send(manager, make_job(manager), [("a.pdf", cv(1)), ("b.pdf", cv(1))])

    work(manager)

    assert len(model.shown("screen")) == 1


def test_two_workers_never_take_the_same_cv_or_twin_cvs(manager, database):
    send(manager, make_job(manager), [("a.pdf", cv(1)), ("b.pdf", cv(1)), ("c.pdf", cv(2))])

    first, second = worker.claim_next(database["app"]), worker.claim_next(database["app"])

    assert first[0] != second[0]
    assert worker.claim_next(database["app"]) is None  # the twin waits for the first one


def test_the_running_app_checks_a_few_at_a_time(app, manager, model):
    running, most, lock = [0], [0], threading.Lock()
    ask = model.ask

    def slow(purpose, *rest):
        with lock:
            running[0] += 1
            most[0] = max(most[0], running[0])
        time.sleep(0.05)
        try:
            return ask(purpose, *rest)
        finally:
            with lock:
                running[0] -= 1

    model.ask = slow
    job_id = make_job(manager)
    send(manager, job_id, [(f"{i}.pdf", cv(i)) for i in range(12)])

    with TestClient(app):  # starts the worker
        deadline = time.time() + 20
        while listing(manager, job_id)["progress"]["checked"] < 12 and time.time() < deadline:
            time.sleep(0.05)

    assert listing(manager, job_id)["progress"]["checked"] == 12
    assert 1 < most[0] <= worker.AT_A_TIME


def test_a_check_cut_off_by_a_restart_goes_back_to_waiting(manager, database):
    send(manager, make_job(manager), [("a.pdf", cv(1))])
    screening_id, _ = worker.claim_next(database["app"])

    screen.reset_interrupted(database["app"])
    work(manager)

    assert rows(database, "select status, tries from screenings") == [{"status": "done", "tries": 2}]
    assert "check interrupted" in [r["action"] for r in rows(database, "select action from events")]


def test_a_cv_that_is_cut_off_three_times_is_marked_failed(manager, database):
    send(manager, make_job(manager), [("a.pdf", cv(1))])
    for _ in range(3):
        worker.claim_next(database["app"])
        screen.reset_interrupted(database["app"])

    assert rows(database, "select status from screenings") == [{"status": "failed"}]


def test_text_can_be_pasted_for_a_scan(manager, model, database):
    job_id = make_job(manager)
    [added] = send(manager, job_id, [("scan.pdf", pdf([]))]).json()["added"]
    text = "Meera Nair\nShe closed 118% of the annual sales target in 2025 and logged deals."

    response = manager.put(f"/api/candidates/{added['id']}/text", json={"text": text})
    model.answers = {"R1": ("met", TARGET)}
    work(manager)

    assert response.status_code == 200
    seen = detail(manager, added["id"])
    assert (seen["status"], seen["pasted_by"], seen["results"][0]["outcome"]) == ("done", "Asha", "met")
    assert "text pasted" in [r["action"] for r in rows(database, "select action from events")]
    assert manager.put(f"/api/candidates/{added['id']}/text", json={"text": text}).status_code == 409


def test_pasted_text_that_is_too_short_is_refused(manager):
    [added] = send(manager, make_job(manager), [("scan.pdf", pdf([]))]).json()["added"]

    assert manager.put(f"/api/candidates/{added['id']}/text", json={"text": "Meera"}).status_code == 422


def test_new_rules_check_everyone_again_and_keep_the_old_results(manager, model, database):
    job_id = make_job(manager)
    model.answers = {"R1": ("met", TARGET)}
    send(manager, job_id, [("a.pdf", cv(1)), ("scan.pdf", pdf([]))])
    work(manager)
    old = rows(database, "select * from results order by id")
    changed = RULES + [{"kind": "good", "text": "Has sold software"}]

    assert manager.post(f"/api/jobs/{job_id}/approve", json={"rules": changed, "base_version": 1}).status_code == 201
    assert listing(manager, job_id)["progress"]["pending"] == 1
    work(manager)

    read, scan = sorted(listing(manager, job_id)["candidates"], key=lambda c: c["file_name"])
    assert (read["version"], scan["version"], scan["status"]) == (2, 2, "needs text")
    assert rows(database, "select * from results order by id")[: len(old)] == old
    assert len(rows(database, "select * from results")) == len(old) + 4


def test_pasting_needs_a_name(visitor):
    assert visitor.put("/api/candidates/1/text", json={"text": "x"}).status_code == 401


def test_a_check_stranded_by_a_database_outage_is_picked_up_again(app, manager, database, monkeypatch):
    send(manager, make_job(manager), [("a.pdf", cv(1))])

    def outage(*args):  # the check cannot even record that it failed
        raise psycopg.OperationalError("database is gone")

    monkeypatch.setattr(screen, "process", outage)
    with pytest.raises(psycopg.OperationalError):
        work(manager)
    monkeypatch.undo()
    assert rows(database, "select status from screenings") == [{"status": "in progress"}]

    worker.recover(database["app"], mine=set())  # no thread is working on it any more
    work(manager)

    assert rows(database, "select status from screenings") == [{"status": "done"}]


def test_recovery_leaves_a_check_that_is_still_running(manager, database):
    send(manager, make_job(manager), [("a.pdf", cv(1))])
    mine = set()
    worker.claim_next(database["app"], mine)

    worker.recover(database["app"], mine)

    assert rows(database, "select status from screenings") == [{"status": "in progress"}]
