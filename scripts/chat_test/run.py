"""Four made-up candidates answer the chat on a running Scout; compares with expected.json.

    SCOUT_URL=http://127.0.0.1:8765 backend/.venv/bin/python scripts/chat_test/run.py
"""

import json
import os
import time
from pathlib import Path

import httpx2 as httpx

HERE = Path(__file__).resolve().parent


def main():
    expected = json.loads((HERE / "expected.json").read_text())
    client = httpx.Client(base_url=os.environ["SCOUT_URL"], timeout=300)
    client.headers["Cookie"] = client.post("/api/login", json={"name": "Test run"}).headers["set-cookie"].split(";")[0]
    job = client.post("/api/jobs", json=expected["job"]).json()["id"]
    client.post(f"/api/jobs/{job}/approve", json={"rules": expected["rules"], "base_version": 0}).raise_for_status()
    questions = [rule["question"] for rule in expected["rules"]]
    out, right, wrong = {}, 0, 0

    for name, person in expected["candidates"].items():
        files = [("files", (f"{name}.txt", person["cv"].encode()))]
        candidate = client.post(f"/api/jobs/{job}/cvs", files=files).json()["added"][0]["id"]
        while client.get(f"/api/candidates/{candidate}").json()["status"] in ("waiting", "in progress"):
            time.sleep(1)
        chat = client.post(f"/api/candidates/{candidate}/invite").json()["path"].replace("/chat/", "/api/chat/")
        state = client.post(f"{chat}/start").json()
        item, waits = 0, []
        while state["status"] == "started":
            last = state["messages"][-1]
            follow_up = last["text"] not in questions
            if not follow_up:
                item = questions.index(last["text"])
            start = time.time()
            state = client.post(f"{chat}/answer",
                                json={"text": person["answers"][item][follow_up], "reply_to": last["id"]}).json()
            waits.append(time.time() - start)

        seen = client.get(f"/api/candidates/{candidate}").json()
        follow_ups = [m for m in seen["chat"]["messages"] if m["reason"]]
        print(f"\n===== {name}: {len(follow_ups)} follow-ups, warning: {seen['chat']['warning']}, "
              f"reply wait {min(waits):.1f}-{max(waits):.1f}s")
        for message in follow_ups:
            print(f"  asked: {message['text']}\n    why: {message['reason']}")
        for result, (outcome, source, conflict) in zip(seen["results"], person["expected"]):
            got = "conflict" if result["conflict"] else result["source"]
            ok = result["outcome"] == outcome and result["conflict"] == conflict and source in (None, got)
            right, wrong = right + ok, wrong + (not ok)
            print(f"  {'ok   ' if ok else 'WRONG'} {result['rule'][:42]:42} {result['outcome']:8} ({got}) "
                  f"quote={result['quote']!r}")
            if not ok:
                print(f"        expected {outcome} ({source}); cv={result['cv']} chat={result['chat']}")
        checks = {"flag": bool(seen["chat"]["warning"]) == person["flagged"],
                  "follow-ups": person.get("min_follow_ups", 0) <= len(follow_ups) <= person.get("max_follow_ups", 8)}
        print("  " + ", ".join(f"{key}: {'ok' if ok else 'WRONG'}" for key, ok in checks.items()))
        out[name] = {"results": seen["results"], "chat": seen["chat"], "group": next(
            c["group"] for c in client.get(f"/api/jobs/{job}/candidates").json()["candidates"] if c["id"] == candidate)}
        print("  group:", out[name]["group"])

    print(f"\nrule results as expected: {right} of {right + wrong}")

    # A new rule must not move any earlier answer.
    before = {n: [(r["rule"], r["outcome"]) for r in o["results"]] for n, o in out.items()}
    extra = expected["rules"] + [{"kind": "good", "text": "Has sold software", "question": "Have you sold software?"}]
    client.post(f"/api/jobs/{job}/approve", json={"rules": extra, "base_version": 1}).raise_for_status()
    while client.get(f"/api/jobs/{job}/candidates").json()["progress"]["pending"]:
        time.sleep(1)
    listing = client.get(f"/api/jobs/{job}/candidates").json()["candidates"]
    moved = []
    for row in listing:
        seen = client.get(f"/api/candidates/{row['id']}").json()
        name = seen["file_name"].removesuffix(".txt")
        now = {r["rule"]: r["outcome"] for r in seen["results"]}
        moved += [(name, rule, old, now[rule]) for rule, old in before[name] if now[rule] != old]
    print("after adding one rule, earlier results that changed:", moved or "none")

    print("\ndecision reasons:")
    candidate = listing[0]["id"]
    for reason, should_warn in expected["reasons"]:
        seen = client.get(f"/api/candidates/{candidate}").json()["seen"]
        response = client.post(f"/api/candidates/{candidate}/decision",
                               json={"choice": "no", "reason": reason, "seen": seen, "keep": False}).json()
        warned = bool(response.get("warning"))
        print(f"  {'ok   ' if warned == should_warn else 'WRONG'} warned={warned} {reason!r} {response.get('warning', '')}")
        out.setdefault("reasons", []).append([reason, should_warn, response.get("warning")])
    (HERE / "out.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
