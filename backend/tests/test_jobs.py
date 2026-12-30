"""Adding a job, writing its rules and approving versions of them."""

from app.models import db

NURSE = {"title": "Ward nurse", "description": "Adult medical ward.\nNights and days."}
REGISTERED = {"kind": "must", "text": "Current nursing registration"}
ICU = {"kind": "good", "text": "Intensive care experience"}


def add_job(manager, **changes):
    response = manager.post("/api/jobs", json=NURSE | changes)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def job(manager, job_id):
    return manager.get(f"/api/jobs/{job_id}").json()


def approve(manager, job_id, rules, base_version=0):
    return manager.post(f"/api/jobs/{job_id}/approve", json={"rules": rules, "base_version": base_version})


def plain(rules):
    return [{"kind": rule["kind"], "text": rule["text"]} for rule in rules]


def events(database):
    with db.connect(database["app"]) as connection:
        return connection.execute("select actor, action, job_id, details from events order by id").fetchall()


def test_a_pasted_job_is_saved_and_recorded(manager, database):
    job_id = add_job(manager)

    saved = job(manager, job_id)

    assert (saved["title"], saved["description"]) == (NURSE["title"], NURSE["description"])
    assert (saved["draft"], saved["versions"]) == ([], [])
    last = events(database)[-1]
    assert (last["actor"], last["action"], last["job_id"]) == ("Asha", "job added", job_id)


def test_blank_or_huge_input_is_refused(manager):
    for bad in ({"title": "  "}, {"description": ""}, {"description": "x" * 50_001}):
        assert manager.post("/api/jobs", json=NURSE | bad).status_code == 422


def test_odd_characters_from_a_pasted_document_are_removed(manager):
    job_id = add_job(manager, description="Ward\x00 nurse")

    assert job(manager, job_id)["description"] == "Ward nurse"


def test_an_unknown_job_is_not_found(manager):
    assert manager.get("/api/jobs/999").status_code == 404
    assert approve(manager, 999, [REGISTERED]).status_code == 404


def test_rules_can_be_saved_and_edited_before_approval(manager):
    job_id = add_job(manager)
    manager.put(f"/api/jobs/{job_id}/rules", json={"rules": [REGISTERED]})

    response = manager.put(f"/api/jobs/{job_id}/rules", json={"rules": [ICU, REGISTERED]})

    assert response.status_code == 200
    saved = job(manager, job_id)
    assert plain(saved["draft"]) == [ICU, REGISTERED]
    assert saved["versions"] == []
    assert saved["unapproved_changes"] is True


def test_rules_need_text_and_a_known_kind(manager):
    job_id = add_job(manager)

    for bad in ({"kind": "must", "text": " "}, {"kind": "maybe", "text": "x"}):
        assert manager.put(f"/api/jobs/{job_id}/rules", json={"rules": [bad]}).status_code == 422


def test_approving_saves_version_1_with_who_and_when(manager, database):
    job_id = add_job(manager)

    assert approve(manager, job_id, [REGISTERED, ICU]).status_code == 201

    saved = job(manager, job_id)
    [version] = saved["versions"]
    assert (version["number"], version["approved_by"]) == (1, "Asha")
    assert version["approved_at"]
    assert plain(version["rules"]) == [REGISTERED, ICU]
    assert saved["unapproved_changes"] is False
    last = events(database)[-1]
    assert (last["actor"], last["action"], last["details"]["version"]) == ("Asha", "rules approved", 1)


def test_at_least_one_must_have_is_needed(manager):
    job_id = add_job(manager)

    response = approve(manager, job_id, [ICU])

    assert response.status_code == 422
    assert "must" in response.json()["detail"]
    assert job(manager, job_id)["versions"] == []


def test_a_change_makes_version_2_and_leaves_version_1_alone(manager):
    job_id = add_job(manager)
    approve(manager, job_id, [REGISTERED, ICU])
    first = job(manager, job_id)["versions"][0]
    changed = [first["rules"][0], first["rules"][1] | {"text": "ICU or emergency experience"}]

    manager.put(f"/api/jobs/{job_id}/rules", json={"rules": changed})
    assert job(manager, job_id)["versions"] == [first]  # saving a draft changes no version

    assert approve(manager, job_id, changed, base_version=1).status_code == 201

    second, still_first = job(manager, job_id)["versions"]
    assert still_first == first
    assert second["number"] == 2
    # An unchanged rule keeps its key, so what was learned about it carries over. A changed one does not.
    assert second["rules"][0]["key"] == first["rules"][0]["key"]
    assert second["rules"][1]["key"] != first["rules"][1]["key"]


def test_approving_without_a_change_makes_no_new_version(manager):
    job_id = add_job(manager)
    approve(manager, job_id, [REGISTERED])

    response = approve(manager, job_id, [REGISTERED], base_version=1)

    assert response.status_code == 409
    assert len(job(manager, job_id)["versions"]) == 1


def test_approving_over_a_version_you_have_not_seen_is_refused(manager):
    job_id = add_job(manager)
    approve(manager, job_id, [REGISTERED])

    response = approve(manager, job_id, [ICU, REGISTERED], base_version=0)

    assert response.status_code == 409
    assert len(job(manager, job_id)["versions"]) == 1


def test_home_shows_what_is_waiting(manager):
    job_id = add_job(manager)
    home = manager.get("/api/home").json()
    assert home["waiting"] == [{"job_id": job_id, "candidate_id": None, "title": "Ward nurse",
                                "who": None, "what": "Write and approve the rules"}]
    assert home["jobs"] == [{"id": job_id, "title": "Ward nurse", "version": None, "is_sample": False, "cvs": 0, "done": 0}]

    approve(manager, job_id, [REGISTERED])
    home = manager.get("/api/home").json()
    assert home["waiting"] == []
    assert home["jobs"][0]["version"] == 1

    manager.put(f"/api/jobs/{job_id}/rules", json={"rules": [REGISTERED, ICU]})
    assert manager.get("/api/home").json()["waiting"][0]["what"] == "Approve the changed rules"
