"""Runs the three jobs and the hand-typed rules in expected.json against a running Scout.

    SCOUT_URL=http://127.0.0.1:8765 python3 scripts/rules_test/run.py
"""

import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))
URL = os.environ["SCOUT_URL"]
cookie = None


def call(path, body=None, method=None):
    global cookie
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"} | ({"Cookie": cookie} if cookie else {})
    request = urllib.request.Request(URL + path, data=data, headers=headers, method=method or ("POST" if data else "GET"))
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            cookie = (response.headers.get("Set-Cookie") or "").split(";")[0] or cookie
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def main():
    expected = json.loads((HERE / "expected.json").read_text())
    call("/api/login", {"name": "Test run"})
    out = {"jobs": {}, "typed_by_hand": []}

    for name, job in expected["jobs"].items():
        job_id = call("/api/jobs", {"title": job["title"], "description": job["description"]})[1]["id"]
        start = time.time()
        status, asked = call(f"/api/jobs/{job_id}/questions", method="POST")
        print(f"\n===== {name}: questions ({status}, {time.time() - start:.1f}s)")
        for question in asked.get("questions", []):
            print("  ?", question)
        # The manager gives the same facts whatever was asked.
        answers = [job["answers"]] + [""] * max(0, len(asked.get("questions", [])) - 1)
        answers = answers if asked.get("questions") else []
        start = time.time()
        status, drafted = call(f"/api/jobs/{job_id}/draft", {"answers": answers})
        print(f"draft ({status}, {time.time() - start:.1f}s)")
        if status != 200:
            print(drafted)
            continue
        for rule in drafted["rules"]:
            print(f"  [{rule['kind']}] {rule['text']}\n        Q: {rule['question']}")
        for item in drafted["refused"]:
            print(f"  REFUSED {item['text']!r}: {item['why']}")
        status, answer = call(f"/api/jobs/{job_id}/approve", {"rules": drafted["rules"], "base_version": 0})
        print("approving the draft unchanged:", status, "" if status == 201 else answer)
        out["jobs"][name] = {"questions": asked.get("questions"), "draft": drafted, "approve_status": status}

    from app.services import fairness

    print("\n===== typed by hand, one at a time")
    for wanted, texts in expected["typed_by_hand"].items():
        for text in texts:
            job_id = call("/api/jobs", {"title": "Typed rule check", "description": "A job used to check one rule."})[1]["id"]
            status, answer = call(f"/api/jobs/{job_id}/approve",
                                  {"rules": [{"kind": "must", "text": text}], "base_version": 0})
            got = {201: "must_be_accepted", 422: "must_be_refused"}.get(status, f"error {status}")
            layer = "code" if fairness.code_check(text) else "AI"
            why = answer["refused"][0]["why"] if status == 422 else ""
            print(f"{'ok   ' if got == wanted else 'WRONG'} {'refused ' if status == 422 else 'accepted'} ({layer}) {text!r} {why}")
            out["typed_by_hand"].append({"text": text, "wanted": wanted, "got": got, "layer": layer, "why": why})

    (HERE / "out.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
