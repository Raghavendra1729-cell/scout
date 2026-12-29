"""Stops Scout and its database in the middle of 30 CVs and checks that nothing is lost.

A real server, a real Postgres and real kill signals. Only the AI is a slow stand-in, so it costs nothing.

    backend/.venv/bin/python scripts/restart_test/run.py <postgres data folder> <port>
"""

import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import httpx2 as httpx  # noqa: E402
import psycopg  # noqa: E402

PG_DATA, PG_PORT = sys.argv[1], sys.argv[2]
OWNER = f"postgresql://postgres@127.0.0.1:{PG_PORT}/restart"
APP = f"postgresql://scout_app:test-app-password@127.0.0.1:{PG_PORT}/restart"
URL = "http://127.0.0.1:8766"


class StandIn(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        time.sleep(1)  # a real call takes a few seconds
        fields = body["response_format"]["json_schema"]["schema"]["required"]
        if "results" in fields:
            text = body["messages"][1]["content"]
            ids = [line.split(":")[0] for line in text.splitlines() if line[:1] == "R" and line[1:2].isdigit()]
            answer = {"results": [{"rule_id": i, "reason": "Nothing said.", "quote": "", "outcome": "unclear"}
                                  for i in ids], "contains_instructions": False}
        elif "verdicts" in fields:
            lines = body["messages"][1]["content"].splitlines()
            answer = {"verdicts": [{"number": n, "fair": True, "why": ""} for n in range(1, len(lines) + 1)]}
        else:
            answer = {"names": [], "addresses": [], "birth_or_age": [], "gender": []}
        data = json.dumps({"choices": [{"message": {"content": json.dumps(answer)}, "finish_reason": "stop"}]}).encode()
        try:
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            pass  # Scout was killed while waiting

    def log_message(self, *args):
        pass


def sql(query, url=OWNER):
    with psycopg.connect(url, autocommit=True) as connection:
        cursor = connection.execute(query)
        return cursor.fetchall() if cursor.description else None


def statuses():
    return dict(sql("select status, count(*) from screenings group by status"))


def wait_for(condition, seconds=90):
    deadline = time.time() + seconds
    while not condition():
        assert time.time() < deadline, f"timed out: {statuses()}"
        time.sleep(0.2)


def main():
    ai = ThreadingHTTPServer(("127.0.0.1", 8767), StandIn)
    threading.Thread(target=ai.serve_forever, daemon=True).start()
    server_database = f"postgresql://postgres@127.0.0.1:{PG_PORT}/postgres"
    sql("drop database if exists restart with (force)", server_database)
    sql("create database restart", server_database)
    env = os.environ | {
        "OWNER_DATABASE_URL": OWNER, "APP_DB_PASSWORD": "test-app-password", "DATABASE_URL": APP,
        "SESSION_SECRET": "local", "FILES_DIR": tempfile.mkdtemp(), "STATIC_DIR": "none",
        "LLM_BASE_URL": "http://127.0.0.1:8767", "LLM_MODEL": "stand-in:test", "LLM_API_KEY": "none",
    }
    subprocess.run([sys.executable, "-m", "app.setup"], cwd=ROOT / "backend", env=env, check=True)

    def start():
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8766", "--log-level", "critical"],
            cwd=ROOT / "backend", env=env)
        wait_for(lambda: _up(), 30)
        return process

    server = start()
    try:
        client = httpx.Client(base_url=URL, timeout=60)
        cookie = client.post("/api/login", json={"name": "Restart test"}).headers["set-cookie"].split(";")[0]
        client.headers["Cookie"] = cookie
        job = client.post("/api/jobs", json={"title": "Test", "description": "A job for the restart test."}).json()["id"]
        rules = [{"kind": "must", "text": "Has done the work"}]
        client.post(f"/api/jobs/{job}/approve", json={"rules": rules, "base_version": 0}).raise_for_status()
        files = [("files", (f"{i}.txt", f"Candidate {i}. Worked in a shop for {i} years, serving customers daily.".encode()))
                 for i in range(30)]
        client.post(f"/api/jobs/{job}/cvs", files=files).raise_for_status()

        wait_for(lambda: statuses().get("done", 0) >= 6)
        server.send_signal(signal.SIGKILL)
        server.wait()
        print("1. app killed (SIGKILL). In the database:", statuses())
        done_before = sql("select screening_id, count(*) from results group by screening_id")

        server = start()
        print("2. app started again:", statuses())
        wait_for(lambda: statuses().get("done", 0) >= 18)

        subprocess.run(["pg_ctl", "-D", PG_DATA, "-m", "immediate", "stop"], check=True, capture_output=True)
        print("3. database stopped in the middle of the batch")
        time.sleep(5)
        subprocess.run(["pg_ctl", "-D", PG_DATA, "-o", f"-p {PG_PORT} -k ''", "-l", f"{PG_DATA}/../log", "start"],
                       check=True, capture_output=True)
        time.sleep(3)
        print("4. database back:", statuses())

        time.sleep(15)
        stuck = statuses()
        print("5. 15 seconds later, app not restarted:", stuck)
        wait_for(lambda: statuses() == {"done": 30}, 60)
        print("6. finished:", statuses())

        after = dict(sql("select screening_id, count(*) from results group by screening_id"))
        print("candidates:", sql("select count(*) from candidates")[0][0],
              "| checks with exactly one result per rule:", sum(1 for n in after.values() if n == 1),
              "| results finished before the kill still there:", all(after.get(i) == n for i, n in done_before))
    finally:
        server.send_signal(signal.SIGKILL)


def _up():
    try:
        return httpx.get(URL + "/api/health", timeout=1).json()["database"] == "ok"
    except (httpx.HTTPError, ValueError):
        return False


if __name__ == "__main__":
    main()
