"""Makes a fresh sample job on a running Scout and compares it with expected.json, which was written first.

    SCOUT_URL=http://127.0.0.1:8765 python3 scripts/sample_test/run.py
"""

import json
import os
import ssl
import time
import urllib.request
from pathlib import Path

URL = os.environ["SCOUT_URL"]
EXPECTED = json.loads(Path(__file__).with_name("expected.json").read_text())
LOCAL = ssl._create_unverified_context() if URL.startswith("https://localhost") else None  # a home-made certificate
cookie = ""


def call(path, body=None):
    global cookie
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(URL + path, data=data, headers={"Content-Type": "application/json", "Cookie": cookie})
    with urllib.request.urlopen(request, timeout=120, context=LOCAL) as response:
        cookie = (response.headers.get("Set-Cookie") or "").split(";")[0] or cookie
        return json.load(response)


call("/api/login", {"name": "Sample test"})
job = call("/api/sample/reset", {})["id"]
while (listed := call(f"/api/jobs/{job}/candidates"))["progress"]["pending"]:
    time.sleep(1)

wrong = 0
for person in listed["candidates"]:
    want = EXPECTED[person["name"] or person["file_name"]]
    page = call(f"/api/candidates/{person['id']}")
    got = {"outcomes": [r["outcome"] for r in sorted(page["results"], key=lambda r: r["rule_id"])],
           "group": page["group"], "warned": any("instructions" in w for w in page["warnings"]), "next": page["next"]}
    different = {key: (want[key], got[key]) for key in got if got[key] != want[key]}
    wrong += bool(different)
    print("ok   " if not different else "WRONG", person["name"] or person["file_name"], different or "")
    for result in page["results"]:
        print(f"        {result['outcome']:8} {result['rule']}: {result['quote'] or result['reason']!r}")
print(f"{len(listed['candidates']) - wrong} of {len(listed['candidates'])} as expected (job {job})")
