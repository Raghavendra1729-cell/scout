"""An unchanged rule keeps its result; groups never claim what was not checked; reasons can be warned about."""

from test_batch import listing
from test_decisions import decide
from test_screening import RULES, TARGET, checked, detail, make_job, rows, upload, work

NEW = {"kind": "must", "text": "Has sold to shops"}


def change(manager, job_id, rules, base=1):
    assert manager.post(f"/api/jobs/{job_id}/approve", json={"rules": rules, "base_version": base}).status_code == 201
    work(manager)


def test_only_a_new_or_reworded_rule_is_sent_to_the_ai(manager, model):
    model.answers = {"R1": ("met", TARGET)}
    job_id = make_job(manager)
    seen = checked(manager, job_id)
    model.answers = {"R1": ("not_met", TARGET)}  # the AI would now say something else

    change(manager, job_id, RULES + [NEW])

    shown = model.shown("screen")[-1]
    assert "Has sold to shops" in shown and RULES[0]["text"] not in shown
    after = detail(manager, seen["id"])
    assert [(r["rule"], r["outcome"], r["kept_from"]) for r in after["results"]] == [
        (RULES[0]["text"], "met", 1), (RULES[1]["text"], "unclear", 1), (RULES[2]["text"], "unclear", 1),
        ("Has sold to shops", "not met", None)]
    assert after["results"][0]["quote"] == TARGET
    assert len(model.shown("find personal details")) == 1  # the same hidden text is used


def test_removing_or_moving_rules_needs_no_ai_call(manager, model):
    job_id = make_job(manager)
    checked(manager, job_id)
    calls = len(model.calls)

    change(manager, job_id, [RULES[1], RULES[0] | {"kind": "good"}, RULES[1] | {"kind": "must", "text": RULES[1]["text"]}])

    assert [purpose for purpose, _ in model.calls[calls:] if purpose != "check fairness"] == []


def test_a_kept_result_still_points_to_the_first_check_after_two_changes(manager, model):
    job_id = make_job(manager)
    seen = checked(manager, job_id)

    change(manager, job_id, RULES[:2])
    change(manager, job_id, RULES[:1], base=2)

    assert detail(manager, seen["id"])["results"][0]["kept_from"] == 1


def test_if_every_must_is_asked_in_the_interview_nobody_is_said_to_have_met_them(manager, model):
    model.answers = {"R1": ("met", TARGET)}
    rules = [{"kind": "must", "text": "Can work nights", "question": "Can you?", "ask": True},
             {"kind": "good", "text": "Has sold software"}]
    job_id = make_job(manager, rules)
    checked(manager, job_id)

    assert listing(manager, job_id)["candidates"][0]["group"] == "check"


def test_an_unfair_decision_reason_is_warned_about_and_not_saved_yet(manager, model, database):
    seen = checked(manager)

    response = decide(manager, seen["id"], "no", "Too many family plans.")

    assert response.status_code == 200 and response.json()["warning"]
    assert rows(database, "select * from decisions") == []
    assert "reason warned" in [r["action"] for r in rows(database, "select action from events")]


def test_the_manager_can_keep_the_reason_and_that_is_recorded(manager, database):
    seen = checked(manager)
    decide(manager, seen["id"], "no", "Too many family plans.")

    assert decide(manager, seen["id"], "no", "Too many family plans.", keep=True).status_code == 201

    [event] = rows(database, "select details from events where action = 'decided'")
    assert event["details"]["warning"]


def test_wording_the_code_knows_is_warned_about_without_the_ai(manager, model):
    seen = checked(manager)
    model.fail = "check reason"

    assert decide(manager, seen["id"], "no", "Male preferred.").json()["warning"]


def test_a_decision_is_not_blocked_when_the_check_cannot_run(manager, model, database):
    seen = checked(manager)
    model.fail = "check reason"

    assert decide(manager, seen["id"], "no", "No software sales.").status_code == 201
    [event] = rows(database, "select details from events where action = 'decided'")
    assert event["details"]["fairness_check"] == "could not run"


def test_the_name_and_phone_are_hidden_before_a_reason_is_checked(manager, model, database):
    seen = checked(manager)

    decide(manager, seen["id"], "no", "Meera Nair did not answer on +91 98765 43210.")

    [shown] = model.shown("check reason")
    assert "Meera" not in shown and "43210" not in shown
    [decision] = rows(database, "select reason from decisions")
    assert decision["reason"].startswith("Meera Nair")  # the record keeps what was written
