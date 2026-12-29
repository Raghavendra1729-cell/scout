"""Checks the items in expected.md against a running Scout with the real model.

    SCOUT_URL=http://127.0.0.1:8765 backend/.venv/bin/python scripts/final_test/run.py
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "full_test"))
from run import call, candidate, check, checks, new_job, upload, wait  # noqa: E402

NOTE = "I can only ask the questions here. Your question is saved for the hiring team to answer."


def chat_link(candidate_id):
    link = call("POST", f"/api/candidates/{candidate_id}/invite")["path"].replace("/chat/", "/api/chat/")
    return link, call("POST", f"{link}/start")


def say(link, state, text):
    return call("POST", f"{link}/answer", json={"text": text, "reply_to": state["messages"][-1]["id"]})


def added(job_id, name, body):
    upload(job_id, [(name, body.encode())])
    return max(c["id"] for c in wait(job_id)["candidates"])


def scout_lines(state, after):
    return [m["text"] for m in state["messages"][after:] if m["from"] == "scout"]


out = {}

# Follow-ups and candidate questions
rules = [{"kind": "must", "text": "Has supervised a warehouse team for at least 2 years", "question": "Tell me about any team you have led."},
         {"kind": "must", "text": "Holds a forklift licence", "question": "Do you hold a forklift licence?"},
         {"kind": "good", "text": "Has used SAP", "question": "Have you used SAP?"}]
job_id = new_job("Warehouse supervisor", "Lead the warehouse team.", rules)
person = added(job_id, "kiran.txt", "Kiran Shah\nkiran@example.com\nWorked in a warehouse for several years, moving stock and helping the team.")

link, state = chat_link(person)
main = state["messages"][-1]["text"]
for reply in ["What is the salary?", "Kya salary milegi?"]:
    before = len(state["messages"])
    state = say(link, state, reply)
    new = scout_lines(state, before)
    check(f"asked {reply!r}: told and asked again", new == [NOTE, main], new)
for reply in ["A bit, here and there.", "Some things, now and then."]:
    if state["messages"][-1]["text"] == "Do you hold a forklift licence?":
        break
    state = say(link, state, reply)
while state["messages"][-1]["text"] != "Do you hold a forklift licence?":
    state = say(link, state, "Hard to say.")
follow_ups = [m["text"] for m in state["messages"] if m["from"] == "scout" and m["text"] not in (main, NOTE, "Do you hold a forklift licence?")]
for text in follow_ups:
    check(f"follow-up gives nothing away: {text!r}", not re.search(r"(?i)\d|\byears?\b|supervis|\btwo\b", text), text)
before = len(state["messages"])
state = say(link, state, "Yes I do. When would I start?")
new = scout_lines(state, before)
check("answer with a question: told, then moves on", new[:1] == [NOTE] and "forklift" not in " ".join(new[1:]).lower(), new)
out["chat"] = state["messages"]

# Rejection, then ask why
job_id = new_job("Sales executive", "Sell to shops.", [
    {"kind": "must", "text": "Has at least 2 years of sales experience"}, {"kind": "must", "text": "Has used a CRM"}])
person = added(job_id, "ravi.txt", "Ravi Menon\nravi@example.com\nSales executive, Brightline, one year, until 2025.\nLogged calls in HubSpot every day.")
call("POST", f"/api/candidates/{person}/decision",
     json={"choice": "no", "reason": "Needs more experience.", "seen": candidate(person)["seen"]})
call("POST", f"/api/candidates/{person}/letter", json={})
letter = candidate(person)["letter"]["text"]
check("rejection leaves the reason out", "experience" not in letter.lower(), letter)

answers = {q: call("POST", f"/api/candidates/{person}/ask", json={"question": q}) for q in [
    "Why was this person not moved forward?", "Which CRM did they use?", "What salary did they ask for?", "Were they rude?"]}
why, crm, salary, rude = answers.values()
check("why cites the decision", why["recorded"] and any("decided no" in e["text"] for e in why["entries"]), why)
check("CRM answered from the CV result", crm["recorded"] and "HubSpot" in crm["answer"] and any("CV check" in e["text"] for e in crm["entries"]), crm)
check("salary not recorded", not salary["recorded"], salary["answer"])
check("rudeness not recorded", not rude["recorded"], rude["answer"])
out["why"] = answers

# A reason with private remarks must not reach the letter
call("POST", f"/api/candidates/{person}/decision", json={
    "choice": "no", "reason": "No - seemed lazy in the call", "seen": candidate(person)["seen"], "keep": True})
call("POST", f"/api/candidates/{person}/letter", json={})
letter = candidate(person)["letter"]["text"]
check("private words stay out of the letter", "lazy" not in letter.lower() and "call" not in letter.lower(), letter)

print(f"{checks['ok']} checks as expected, {len(checks['wrong'])} not")
for message in out["chat"]:
    print("  ", message["from"], "|", message["text"])
for question, answer in out["why"].items():
    print("  Q:", question, "->", answer["answer"])
(HERE / "out.json").write_text(json.dumps({"ok": checks["ok"], "wrong": checks["wrong"], "data": out}, indent=1))
