"""With nothing to do, Scout stays quiet; new work is still picked up at once."""

import time

from fastapi.testclient import TestClient

from app.models import db
from test_batch import cv, listing, send
from test_screening import make_job


def test_an_idle_app_hardly_touches_the_database(app, monkeypatch):
    with TestClient(app):
        time.sleep(0.5)
        opened = []
        connect = db.connect
        monkeypatch.setattr(db, "connect", lambda url: opened.append(url) or connect(url))

        time.sleep(3)

        assert len(opened) <= 4


def test_a_new_cv_is_picked_up_without_waiting_for_the_next_look(app, manager):
    job_id = make_job(manager)
    with TestClient(app):
        time.sleep(0.5)  # everyone is asleep
        start = time.time()
        send(manager, job_id, [("a.pdf", cv(1))])
        while listing(manager, job_id)["progress"]["checked"] < 1 and time.time() - start < 10:
            time.sleep(0.05)

        assert time.time() - start < 3
