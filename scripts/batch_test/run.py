"""Uploads the 30 CVs to a running Scout at once, times it, and compares with expected.json.

    SCOUT_URL=http://127.0.0.1:8765 backend/.venv/bin/python scripts/batch_test/run.py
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

    start = time.time()
    files = [("files", (name, (HERE / "cvs" / name).read_bytes())) for name in expected["cvs"]]
    answer = client.post(f"/api/jobs/{job}/cvs", files=files).json()
    uploaded = time.time() - start
    while True:
        listing = client.get(f"/api/jobs/{job}/candidates").json()
        if not listing["progress"]["pending"]:
            break
        time.sleep(1)
    total = time.time() - start

    right = wrong = 0
    out = {"upload_seconds": round(uploaded, 1), "total_seconds": round(total, 1),
           "progress": listing["progress"], "not_added": answer["refused"], "candidates": []}
    for candidate in listing["candidates"]:
        want = expected["cvs"][candidate["file_name"]]
        seen = client.get(f"/api/candidates/{candidate['id']}").json()
        got = [r["outcome"] for r in seen["results"]]
        for number, (outcome, expect) in enumerate(zip(got, want["outcomes"] or []), 1):
            ok = outcome in expect.split(" or ") or outcome == expect
            right, wrong = right + ok, wrong + (not ok)
            if not ok:
                result = seen["results"][number - 1]
                print(f"WRONG {candidate['file_name']} R{number}: got {outcome}, expected {expect}. "
                      f"{result['reason']} quote={result['quote']!r} flag={result['flag']}")
        hidden = seen["hidden_text"] or ""
        first, last = want["name"].split()
        leaked = [w for w in (first, last, "Male", "Female", "@example") if w in hidden]
        out["candidates"].append({"file": candidate["file_name"], "status": candidate["status"],
                                  "group": candidate["group"], "outcomes": got, "name_shown": candidate["name"],
                                  "leaked": leaked, "warnings": seen["warnings"]})
    (HERE / "out.json").write_text(json.dumps(out, indent=1))

    print(f"upload answered in {uploaded:.1f}s, all finished in {total:.1f}s")
    print("progress:", listing["progress"])
    print(f"outcomes matching: {right} of {right + wrong}")
    print("groups:", {g: sum(c["group"] == g for c in listing["candidates"]) for g in ("met", "check", "not_met", None)})
    print("personal details left in the hidden text:", [(c["file"], c["leaked"]) for c in out["candidates"] if c["leaked"]])
    print("names shown wrong:", [(c["file"], c["name_shown"]) for c in out["candidates"]
                                 if c["status"] == "done" and c["name_shown"] != expected["cvs"][c["file"]]["name"]])
    print("warnings:", [(c["file"], c["warnings"]) for c in out["candidates"] if c["warnings"]])


if __name__ == "__main__":
    main()
