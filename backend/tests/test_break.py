"""Trying to break it: wrong ids, bad characters, long text, double clicks, two people at once, the AI down."""

import threading

import pytest

from test_chat import ANSWERS, finish, interviewed
from test_decisions import decide
from test_screening import RULES, checked, detail, job_of, make_job, rows, work


def together(*calls):
    """Runs the calls at the same moment and returns their responses."""
    barrier, answers = threading.Barrier(len(calls)), [None] * len(calls)

    def run(number, call):
        barrier.wait()
        answers[number] = call()

    threads = [threading.Thread(target=run, args=pair) for pair in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return answers


def count(database, table, where="true"):
    return len(rows(database, f"select 1 from {table} where {where}"))


# ---- wrong ids

@pytest.mark.parametrize("number", ["999999", "99999999999999999999", "-1"])
def test_wrong_ids_get_a_clear_refusal_not_a_crash(manager, number):
    for method, path, body in [
        ("get", f"/api/jobs/{number}", None), ("get", f"/api/candidates/{number}", None),
        ("get", f"/api/jobs/{number}/candidates", None), ("put", f"/api/jobs/{number}/rules", {"rules": []}),
        ("post", f"/api/jobs/{number}/questions", {}), ("post", f"/api/jobs/{number}/advert", {}),
        ("post", f"/api/jobs/{number}/close", {"closed": True}), ("post", f"/api/candidates/{number}/invite", {}),
        ("post", f"/api/candidates/{number}/check", {}), ("post", f"/api/candidates/{number}/assess", {}),
        ("post", f"/api/candidates/{number}/letter", {}), ("put", f"/api/letters/{number}", {"text": "x"}),
        ("post", f"/api/letters/{number}/sent", {}),
    ]:
        response = manager.request(method, path, json=body)
        assert 400 <= response.status_code < 500, f"{method} {path} gave {response.status_code}"


# ---- characters that cannot be saved, and very long text

@pytest.mark.parametrize("bad", ["a\u0000b", "a\ud800b"])
def test_characters_the_database_cannot_hold_are_refused_not_crashed_on(manager, model, bad):
    seen = checked(manager)
    candidate_id = seen["id"]
    import json

    for method, path, body in [
        ("post", f"/api/candidates/{candidate_id}/decision", {"choice": "no", "reason": bad, "seen": seen["seen"]}),
        ("post", f"/api/candidates/{candidate_id}/ask", {"question": bad}),
        ("post", "/api/jobs", {"title": bad, "description": "x"}),
    ]:
        response = manager.request(method, path, content=json.dumps(body), headers={"Content-Type": "application/json"})
        assert response.status_code < 500, f"{path} gave {response.status_code}"
    decide(manager, candidate_id, "yes", "Good.")
    for body in [{"salary": bad}, {"terms": bad}]:
        response = manager.post(f"/api/candidates/{candidate_id}/letter", content=json.dumps(body),
                                headers={"Content-Type": "application/json"})
        assert response.status_code < 500


def test_very_long_text_is_refused_everywhere(manager, visitor, model):
    seen, link = interviewed(manager, model)
    long = "a" * 200_000

    for response in [
        manager.post("/api/jobs", json={"title": long, "description": "x"}),
        manager.post("/api/jobs", json={"title": "x", "description": long}),
        manager.post(f"/api/candidates/{seen['id']}/decision", json={"choice": "no", "reason": long, "seen": "1-1"}),
        manager.post(f"/api/candidates/{seen['id']}/ask", json={"question": long}),
        manager.post(f"/api/candidates/{seen['id']}/letter", json={"salary": long}),
        visitor.post(f"{link}/answer", json={"text": long, "reply_to": 1}),
        visitor.post("/api/login", json={"name": long}),
    ]:
        assert response.status_code == 422


# ---- double clicks

def test_clicking_add_job_twice_adds_one_job(manager, database):
    body = {"title": "Cook", "description": "Cook lunch."}

    together(lambda: manager.post("/api/jobs", json=body), lambda: manager.post("/api/jobs", json=body))

    assert count(database, "jobs") == 1


def test_clicking_decide_twice_records_one_decision(manager, database):
    seen = checked(manager)
    body = {"choice": "no", "reason": "No software sales.", "seen": seen["seen"]}
    path = f"/api/candidates/{seen['id']}/decision"

    answers = together(lambda: manager.post(path, json=body), lambda: manager.post(path, json=body))

    assert [a.status_code for a in answers] == [201, 201]
    assert count(database, "decisions") == 1


def test_clicking_draft_approve_and_sent_twice_does_each_once(manager, database):
    seen = checked(manager)
    decide(manager, seen["id"], "no", "No software sales.")
    path = f"/api/candidates/{seen['id']}/letter"

    together(lambda: manager.post(path, json={}), lambda: manager.post(path, json={}))
    letter = detail(manager, seen["id"])["letter"]["id"]
    together(lambda: manager.post(f"/api/letters/{letter}/approve"), lambda: manager.post(f"/api/letters/{letter}/approve"))
    together(lambda: manager.post(f"/api/letters/{letter}/sent"), lambda: manager.post(f"/api/letters/{letter}/sent"))

    assert count(database, "drafts", "kind = 'rejection'") == 1
    for action in ["letter drafted", "letter approved", "letter marked as sent"]:
        assert count(database, "events", f"action = '{action}'") == 1, action


def test_clicking_approve_advert_and_close_twice_does_each_once(manager, database):
    job_id = make_job(manager, RULES)
    words = {"advert": "We need a sales executive.", "outreach": "Hello, we are hiring."}
    path = f"/api/jobs/{job_id}/advert/approve"

    together(lambda: manager.post(path, json=words), lambda: manager.post(path, json=words))
    close = lambda: manager.post(f"/api/jobs/{job_id}/close", json={"closed": True})
    together(close, close)

    assert count(database, "drafts", "kind = 'advert'") == 1
    assert count(database, "events", "action = 'job closed'") == 1


def test_clicking_apply_twice_adds_one_candidate(manager, visitor, database):
    from test_advert import CV, open_job, send_application

    _, link = open_job(manager)

    together(lambda: send_application(visitor, link, data=CV), lambda: send_application(visitor, link, data=CV))

    assert count(database, "candidates") == 1


def test_clicking_approve_rules_invite_and_answer_twice_does_each_once(manager, visitor, model, database):
    job_id = make_job(manager, RULES)
    changed = {"rules": [{"kind": "must", "text": "Has sold software"}], "base_version": 1}
    approve = lambda: manager.post(f"/api/jobs/{job_id}/approve", json=changed)
    assert sorted(a.status_code for a in together(approve, approve)) == [201, 409]

    seen, link = interviewed(manager, model)
    invite = lambda: manager.post(f"/api/candidates/{seen['id']}/invite")
    together(invite, invite)
    together(lambda: visitor.post(f"{link}/start"), lambda: visitor.post(f"{link}/start"))
    asked = visitor.get(link).json()["messages"][-1]["id"]
    reply = lambda: visitor.post(f"{link}/answer", json={"text": ANSWERS[0], "reply_to": asked})
    together(reply, reply)

    assert count(database, "interviews") == 1
    assert count(database, "messages", "sender = 'candidate'") == 1


# ---- two people on one job

def test_a_second_person_cannot_decide_without_seeing_the_first_decision(manager, database):
    seen = checked(manager)
    decide(manager, seen["id"], "yes", "Strong sales record.")

    stale = manager.post(f"/api/candidates/{seen['id']}/decision",
                         json={"choice": "no", "reason": "No software sales.", "seen": seen["seen"]})

    assert stale.status_code == 409
    assert count(database, "decisions") == 1


def test_a_letter_cannot_be_approved_if_someone_else_changed_it(manager):
    seen = checked(manager)
    decide(manager, seen["id"], "no", "No software sales.")
    manager.post(f"/api/candidates/{seen['id']}/letter", json={})
    letter = detail(manager, seen["id"])["letter"]
    manager.put(f"/api/letters/{letter['id']}", json={"text": "Changed by a colleague."})

    response = manager.post(f"/api/letters/{letter['id']}/approve", json={"text": letter["text"]})

    assert response.status_code == 409


# ---- the AI down in the middle

def test_with_the_ai_down_nothing_crashes_and_nothing_counts_against_the_person(manager, visitor, model, database):
    seen, link = interviewed(manager, model)
    model.fail = "all"
    job_id = seen["job_id"]

    for response in [
        manager.post(f"/api/candidates/{seen['id']}/ask", json={"question": "Why?"}),
        manager.post(f"/api/jobs/{job_id}/advert"),
    ]:
        assert response.status_code == 503
    manager.post(f"/api/jobs/{job_id}/cvs", files=[("files", ("new.txt", b"Meera Nair sold software to shops across the whole city for four years, and more."))])
    work(manager)
    newest = max(manager.get(f"/api/jobs/{job_id}/candidates").json()["candidates"], key=lambda c: c["id"])
    assert (newest["status"], newest["group"]) == ("failed", None)

    assert visitor.post(f"{link}/start").status_code == 200
    for text in ANSWERS:  # the candidate is never held up
        asked = visitor.get(link).json()["messages"][-1]["id"]
        assert visitor.post(f"{link}/answer", json={"text": text, "reply_to": asked}).status_code == 200
    assert visitor.get(link).json()["status"] == "finished"

    model.fail = None
    assert manager.post(f"/api/candidates/{newest['id']}/check").status_code == 200
    assert manager.post(f"/api/candidates/{seen['id']}/assess").status_code == 200
