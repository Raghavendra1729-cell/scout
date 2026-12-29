"""Uploads the two test CVs to a running Scout and compares the results with expected.json.

    SCOUT_URL=http://127.0.0.1:8765 python3 scripts/cv_test/run.py
"""

import http.cookiejar
import json
import os
import time
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL = os.environ["SCOUT_URL"]
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
cookie = None


def call(path, body=None, content_type="application/json"):
    global cookie
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    headers = {"Content-Type": content_type} if data else {}
    if cookie:
        headers["Cookie"] = cookie  # sent by hand: the cookie is "secure" and this run is on http
    with opener.open(urllib.request.Request(URL + path, data=data, headers=headers), timeout=300) as response:
        cookie = (response.headers.get("Set-Cookie") or "").split(";")[0] or cookie
        return json.load(response)


def upload(job_id, path):
    boundary = uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{path.name}"\r\n'
            f"Content-Type: application/pdf\r\n\r\n").encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    added = call(f"/api/jobs/{job_id}/cvs", body, f"multipart/form-data; boundary={boundary}")["added"][0]["id"]
    while call(f"/api/candidates/{added}")["status"] in ("waiting", "in progress"):
        time.sleep(1)
    return added


def main():
    expected = json.loads((HERE / "expected.json").read_text())
    (HERE / "out").mkdir(exist_ok=True)
    call("/api/login", {"name": "Test run"})
    job_id = call("/api/jobs", expected["job"])["id"]
    call(f"/api/jobs/{job_id}/approve", {"rules": expected["rules"], "base_version": 0})

    for file_name, want in expected["cvs"].items():
        start = time.time()
        seen = call(f"/api/candidates/{upload(job_id, HERE / file_name)}")
        print(f"\n===== {file_name}: {seen['status']} in {time.time() - start:.1f}s, name shown: {seen['name']}")
        if seen["status"] != "done":
            print("error:", seen["error"])
            continue
        (HERE / "out" / f"{file_name}.json").write_text(json.dumps(seen, indent=1))
        (HERE / "out" / f"{file_name}.hidden.txt").write_text(seen["hidden_text"])

        right = 0
        for number, (result, expect) in enumerate(zip(seen["results"], want["outcomes"]), 1):
            ok = result["outcome"] == expect
            right += ok
            print(f"R{number} {'ok   ' if ok else 'WRONG'} got {result['outcome']}, expected {expect}")
            print(f"     reason: {result['reason']}")
            print(f"     line:   {result['quote']!r}")
            if result["flag"]:
                print(f"     flag:   {result['flag']}")
        print(f"matched {right}/{len(want['outcomes'])}")
        print("warnings:", seen["warnings"] or "none")
        print("should be hidden but is not:", [s for s in want["must_hide"] if s in seen["hidden_text"]] or "nothing")
        print("should be kept but is gone: ", [s for s in want["must_keep"] if s not in seen["hidden_text"]] or "nothing")
        print("----- hidden text -----")
        print(seen["hidden_text"])


if __name__ == "__main__":
    main()
