"""The manager's decision, and the whole story of one candidate in order of time."""

import json

from app.services import scoring

from test_batch import listing
from test_screening import RULES, TARGET, checked, detail, make_job, rows, work


def decide(manager, candidate_id, choice="yes", reason="Strong sales record.", seen=None, keep=False):
    seen = seen or manager.get(f"/api/candidates/{candidate_id}").json().get("seen", "")
    return manager.post(f"/api/candidates/{candidate_id}/decision",
                        json={"choice": choice, "reason": reason, "seen": seen, "keep": keep})


def test_the_manager_decides_with_a_reason(manager, database):
    seen = checked(manager)

    assert decide(manager, seen["id"]).status_code == 201

    [decision] = detail(manager, seen["id"])["decisions"]
    assert (decision["choice"], decision["reason"], decision["decided_by"], decision["version"]) == (
        "yes", "Strong sales record.", "Asha", 1)
    assert listing(manager, seen["job_id"])["candidates"][0]["decision"] == "yes"


def test_no_reason_no_decision(manager, database):
    seen = checked(manager)

    for reason in ["", "   ", "\n"]:
        assert decide(manager, seen["id"], reason=reason).status_code == 422
    assert manager.post(f"/api/candidates/{seen['id']}/decision", json={"choice": "yes"}).status_code == 422
    assert decide(manager, seen["id"], choice="maybe").status_code == 422
    assert rows(database, "select * from decisions") == []


def test_a_changed_decision_keeps_the_old_one(manager, database):
    seen = checked(manager)
    decide(manager, seen["id"], "no", "No software sales.")

    decide(manager, seen["id"], "yes", "Spoke to their referee.")

    assert [d["choice"] for d in detail(manager, seen["id"])["decisions"]] == ["yes", "no"]
    assert len(rows(database, "select * from decisions")) == 2
    assert listing(manager, seen["job_id"])["candidates"][0]["decision"] == "yes"


def test_the_history_tells_the_whole_story_in_order(manager, model):
    model.answers = {"R1": ("met", TARGET)}
    job_id = make_job(manager)
    seen = checked(manager, job_id)
    decide(manager, seen["id"], "no", "Position filled.")
    manager.post(f"/api/jobs/{job_id}/approve", json={"rules": RULES[:2], "base_version": 1})
    work(manager)

    after = detail(manager, seen["id"])

    history = after["history"]
    assert [entry["action"] for entry in history] == [
        "job added", "rules approved", "cv uploaded", "cv checked", "decided", "rules approved", "cv checked"]
    assert [entry["at"] for entry in history] == sorted(entry["at"] for entry in history)
    assert (history[4]["actor"], history[4]["why"], history[4]["choice"]) == ("Asha", "Position filled.", "no")
    # each check keeps its own results, proof and reasons
    first, second = history[3], history[6]
    assert (first["version"], len(first["results"]), first["results"][0]["quote"]) == (1, 3, TARGET)
    assert (second["version"], len(second["results"])) == (2, 2)
    # the decision stays, and says it was made on older rules
    assert after["decisions"][0]["version"] == 1 and after["latest_version"] == 2


def test_a_decision_can_be_made_on_a_cv_that_could_not_be_read(manager):
    from files import pdf

    job_id = make_job(manager)
    [added] = manager.post(f"/api/jobs/{job_id}/cvs", files=[("files", ("scan.pdf", pdf([])))]).json()["added"]

    assert decide(manager, added["id"], "no", "Withdrew by phone.").status_code == 201


def test_deciding_needs_a_name_and_a_real_candidate(visitor, manager):
    assert decide(manager, 999).status_code == 404
    visitor.cookies.clear()
    assert decide(visitor, 1).status_code == 401


def test_a_decision_on_results_that_have_since_changed_is_refused(manager, database):
    job_id = make_job(manager)
    seen = checked(manager, job_id)
    manager.post(f"/api/jobs/{job_id}/approve", json={"rules": RULES[:2], "base_version": 1})

    response = decide(manager, seen["id"], seen=seen["seen"])

    assert response.status_code == 409 and "Look at them" in response.json()["detail"]
    assert rows(database, "select * from decisions") == []


def test_the_record_gives_the_short_result_the_next_step_and_the_cv_as_read(manager, model):
    model.answers = {"R1": ("met", TARGET), "R2": ("met", "logged every deal in Salesforce.")}

    seen = checked(manager)

    assert (seen["group"], seen["good_met"], seen["good_total"]) == ("met", 0, 1)
    assert (seen["next"], seen["next_is_yours"]) == ("ready for your decision", True)
    # Enough to check a quoted line, without handing out how to reach the person on a site with no login.
    assert "Meera Nair" in seen["cv_text"] and "She closed 118% of the annual sales target" in seen["cv_text"]
    everything = json.dumps(seen)  # nowhere in the whole answer, not only in that field
    assert "markers" not in seen
    for private in ["meera.nair@example.com", "98450", "Female"]:
        assert private not in everything


def test_something_saved_while_the_page_was_being_read_makes_that_page_old(manager, monkeypatch):
    seen = checked(manager)
    read = scoring.current

    def someone_else_decides_meanwhile(*args, **more):
        monkeypatch.setattr(scoring, "current", read)
        assert decide(manager, seen["id"], "no", "Position filled.", seen=seen["seen"]).status_code == 201
        return read(*args, **more)

    monkeypatch.setattr(scoring, "current", someone_else_decides_meanwhile)
    page = detail(manager, seen["id"])
    assert decide(manager, seen["id"], seen=page["seen"]).status_code == 409


def test_the_history_names_the_ai_model(manager, model):
    [check] = [entry for entry in detail(manager, checked(manager)["id"])["history"] if entry["action"] == "cv checked"]
    assert check["model"] == model.name
