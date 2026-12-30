"""The last fixes, tried with the real model. What we expect is in expected.md.

    SCOUT_URL=http://127.0.0.1:8765 backend/.venv/bin/python scripts/round_test/run.py
"""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "full_test"))
from run import call, candidate, check, checks, new_job, upload, wait  # noqa: E402

out = {}
CLOSED = re.compile(r"(?i)^(have|has|do|does|did|are|is|were|was|can|could|will|would) ")


def rule(text, question, ask=False, kind="must"):
    return {"kind": kind, "text": text, "question": question, "ask": ask}


def one(job_id, name, body):
    upload(job_id, [(name, body.encode())])
    return next(c["id"] for c in wait(job_id)["candidates"] if c["file_name"] == name)


def decide(who, choice, reason):
    call("POST", f"/api/candidates/{who}/decision", json={"choice": choice, "reason": reason, "seen": candidate(who)["seen"]})


def ask(who, question):
    return call("POST", f"/api/candidates/{who}/ask", json={"question": question})


def says(text, *parts):
    return all(re.search(part, text, re.I) for part in parts)


# ---------------------------------------------------------------- ask why

NURSE = [rule("Holds a current nursing registration", "Which nursing registration do you hold, and until when is it valid?"),
         rule("Has worked in an ICU for at least two years", "How long have you worked in an ICU, and what did you do there?"),
         rule("Can work night shifts", "Can you work night shifts?", True),
         rule("Can work in Jaipur", "Can you work in Jaipur?", True)]
DIVYA = "Divya Menon\ndivya@example.com\nRegistered nurse, state nursing council registration valid to 2029.\nStaff nurse, City Hospital general ward, 2021 to present."


def ask_why():
    job_id = new_job("ICU nurse", "ICU nurse in Jaipur.", NURSE)
    divya = one(job_id, "divya.txt", DIVYA)
    decide(divya, "yes", "Her registration is current and we need someone soon.")
    answers = {q: ask(divya, q) for q in [
        "Which rules are not proven and why?", "What was not checked before the decision?", "Did she do a chat?",
        "Why was she chosen and what was not checked?", "What salary did she ask for?"]}
    proven, before, chat, chosen, salary = answers.values()
    all_met = r"\ball (the )?(rules|must-haves|requirements)( \w+)? (are|were) (met|proven)"
    check("not proven: names the ICU, nights and Jaipur", says(proven["answer"], "ICU", "night", "Jaipur"), proven["answer"])
    check("not proven: does not say all are met", not re.search(all_met, proven["answer"], re.I), proven["answer"])
    check("before the decision: names nights and Jaipur", says(before["answer"], "night", "Jaipur"), before["answer"])
    check("chat: no, not invited", chat["recorded"] and says(chat["answer"], r"\bno\b|not|never"), chat["answer"])
    check("chosen: the reason and what was not checked", says(chosen["answer"], "registration", "night", "Jaipur"), chosen["answer"])
    check("salary: not recorded", not salary["recorded"], salary["answer"])

    invited = one(job_id, "farah.txt", DIVYA.replace("Divya Menon", "Farah Ali").replace("divya@", "farah@"))
    call("POST", f"/api/candidates/{invited}/invite")
    decide(invited, "yes", "Her registration is current.")
    answers["(invited, not started) Did they do a chat?"] = found = ask(invited, "Did they do a chat?")
    check("chat: invited, not started", found["recorded"] and says(found["answer"], "invited", "not|never"), found["answer"])
    return {q: a["answer"] for q, a in answers.items()}


# ---------------------------------------------------------------- questions

JOBS = {
    "ICU nurse": "Staff nurse for our ICU in Jaipur. At least 2 years in an ICU. Current nursing registration. BLS certificate. Knows ventilators. Night shifts, 3 a week.",
    "Delivery driver": "Driver to deliver bread to 20 shops. Valid LMV licence. Minimum 1 year driving a van. Starts 5 am. Should know Jaipur roads. Good to have: basic phone app use.",
    "Accountant": "Accountant for a trading firm. B.Com. 3+ years of bookkeeping. Tally and GST returns every month. Travel to the Ajmer branch twice a month.",
    "Cook": "Cook for a school kitchen, 300 meals a day. 2 years in a large kitchen. Food safety certificate. Weekdays 6 to 2.",
}


def questions(name):
    job_id = call("POST", "/api/jobs", json={"title": name, "description": JOBS[name]})["id"]
    drafted = call("POST", f"/api/jobs/{job_id}/draft", json={"answers": []})["rules"]
    for r in drafted:
        given = set(re.findall(r"\d+", r["text"])) & set(re.findall(r"\d+", r["question"] or ""))
        check(f"{name}: no number given away in {r['question']!r}", r["ask"] or not given, r["text"])
        check(f"{name}: open question {r['question']!r}", r["ask"] or not CLOSED.match(r["question"] or ""), r["text"])
        # Shifts, place, travel: the candidate must be told which, or cannot answer.
        plain = (given or not re.search(r"\d", r["text"])) and not re.search(
            r"(?i)this (job|role)|as (required|needed)|the (job|role) (needs|requires)", r["question"] or "")
        check(f"{name}: says which time or place in {r['question']!r}", not r["ask"] or plain, r["text"])
    return [[r["text"], r["ask"], r["question"]] for r in drafted]


# ---------------------------------------------------------------- advert

DRIVER = """Delivery driver for a family bakery in Jaipur, near Raja Park.
Deliver bread and cakes to shops in our van. Timing 5 am to 1 pm, six days a week.{pay}
Must have a valid driving licence and 1 year of van driving.
Male only, under 30. Unmarried preferred."""
UNFAIR = r"\bmale\b|\bmen\b|under 30|unmarried|\bsingle\b|young"


def advert(pay):
    job_id = call("POST", "/api/jobs", json={"title": "Delivery driver", "description": DRIVER.format(pay=pay)})["id"]
    drafted = call("POST", f"/api/jobs/{job_id}/draft", json={"answers": []})
    call("POST", f"/api/jobs/{job_id}/approve", json={"rules": drafted["rules"], "base_version": 0})
    words = call("POST", f"/api/jobs/{job_id}/advert")
    text = words["advert"] + "\n" + words["outreach"]
    what = "advert with pay" if pay else "advert without pay"
    check(f"{what}: bakery, Jaipur, hours", says(words["advert"], "bakery", "Jaipur", r"5 ?(:00 ?)?(am|a\.m\.)", r"1 ?(:00 ?)?(pm|p\.m\.)"), text)
    check(f"{what}: nothing unfair", not re.search(UNFAIR, text, re.I), text)
    if pay:
        check(f"{what}: the pay as written", "18,000" in text or "18000" in text, text)
    else:
        check(f"{what}: no word about pay", not re.search(r"(?i)salary|\bpay\b|\brs\b|₹|wage", text), text)
    return words


# ---------------------------------------------------------------- the driver: place, Hinglish, conflict

def driver():
    rules = [rule("Lives in or near Jaipur", "Where do you live now?"),
             rule("Has a driving licence", "Which driving licence do you hold, and until when is it valid?"),
             rule("Has done dispatch work", "What dispatch work have you done, and for how long?"),
             rule("Can start at 5 am", "Can you start at 5 am?", True)]
    job_id = new_job("Delivery driver", "Bakery driver.", rules)
    who = one(job_id, "imran.txt", "Imran Khan\nimran@example.com\nAddress: 14 Made Up Lane, Jaipur 302004\n\n"
              "Dispatch assistant, Pink City Couriers, 2021 to present.\nLoad the van and deliver parcels.")
    place = candidate(who)["results"][0]
    check("place: unclear, and says it is hidden on purpose", place["outcome"] == "unclear" and "on purpose" in place["reason"], place["reason"])

    link = call("POST", f"/api/candidates/{who}/invite")["path"].replace("/chat/", "/api/chat/")
    state = call("POST", f"{link}/start")
    replies = {rules[0]["question"]: "jaipur me hi rehta hu, raja park", rules[1]["question"]: "LMV licence hai, 2031 tak valid",
               rules[2]["question"]: "nahi bhai dispatch ka kaam kabhi nahi kiya", rules[3]["question"]: "haan 5 baje aa jaunga"}
    asked, reply = False, ""
    while state["status"] == "started":
        last = state["messages"][-1]["text"]
        if last == rules[1]["question"] and not asked:
            asked, reply = True, "Salary kitni hai?"
        else:
            reply = replies.get(last, reply if reply != "Salary kitni hai?" else replies[rules[1]["question"]])
        state = call("POST", f"{link}/answer", json={"text": reply, "reply_to": state["messages"][-1]["id"]})

    seen = candidate(who)
    check("his question is on top", seen["asked"] == ["Salary kitni hai?"], seen["asked"])
    got = [(r["outcome"], r["conflict"]) for r in seen["results"]]
    check("Hinglish answers: place, licence and 5 am met", [got[0], got[1], got[3]] == [("met", False)] * 3, got)
    check("dispatch is a conflict", got[2] == ("unclear", True), got[2])
    if got[2][1]:
        call("POST", f"/api/candidates/{who}/resolve", json={"rule_id": seen["results"][2]["rule_id"], "outcome": "not met",
             "reason": "He confirmed on the phone that he only loaded the van.", "seen": seen["seen"]})
        settled = candidate(who)["results"][2]
        check("settled: not met, by the manager", (settled["outcome"], settled["source"]) == ("not met", "manager"), settled)
    return {"id": who, "results": candidate(who)["results"], "chat": seen["chat"]["messages"]}


if __name__ == "__main__":
    with ThreadPoolExecutor(8) as pool:
        parts = {"ask why": pool.submit(ask_why), "driver": pool.submit(driver),
                 "advert with pay": pool.submit(advert, " Salary Rs 18,000 a month."), "advert without pay": pool.submit(advert, ""),
                 **{f"questions: {name}": pool.submit(questions, name) for name in JOBS}}
        out = {name: part.result() for name, part in parts.items()}
    print(f"\n{checks['ok']} checks as expected, {len(checks['wrong'])} not")
    for name in ("ask why", "advert with pay", "advert without pay", *(f"questions: {n}" for n in JOBS)):
        print(f"\n## {name}\n" + (json.dumps(out[name], indent=1, ensure_ascii=False)))
    print("driver:", out["driver"]["id"])
    (HERE / "out.json").write_text(json.dumps({"ok": checks["ok"], "wrong": checks["wrong"], "data": out}, indent=1, ensure_ascii=False))
