"""Second security review: Word files, several readers at once, contact pieces, warnings after a rules change."""

import threading

import pytest

from app import chat, extract
from files import lines, pdf, word
from test_applicant_privacy import BARE
from test_batch import listing
from test_screening import detail, make_job, work


def test_a_word_file_is_also_read_in_the_separate_process(monkeypatch):
    monkeypatch.setattr(extract, "SECONDS", 0.01)

    with pytest.raises(extract.Unreadable, match="too long or too much memory"):
        extract.read(word(paragraphs=["Meera Nair sold software to shops for four years."]), "cv.docx")


def test_a_very_long_word_file_is_still_refused_as_too_long():
    with pytest.raises(extract.Refused, match="too long"):
        extract.read(word(paragraphs=["word " * 3000] * 4), "cv.docx")


def test_only_two_files_are_read_at_once(monkeypatch):
    running, most = [], []

    def slow(*args, **kwargs):
        running.append(1)
        most.append(len(running))
        threading.Event().wait(0.05)
        running.pop()
        raise extract.subprocess.TimeoutExpired("reader", 1)

    monkeypatch.setattr(extract.subprocess, "run", slow)
    data = pdf(lines("Meera Nair"))

    def read():
        with pytest.raises(extract.Unreadable):
            extract.read(data, "cv.pdf")

    threads = [threading.Thread(target=read) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert max(most) == 2


def test_any_part_of_the_typed_contact_that_is_not_a_label_is_hidden():
    person = {"name": None, "applicant_name": None, "markers": {},
              "applicant_contact": "Telegram:priyankaiyer (skype=pri.iyer)"}

    hidden, _ = chat.mask(person, "I am priyankaiyer, or pri.iyer. Reach me on telegram.")

    assert "priyankaiyer" not in hidden and "pri.iyer" not in hidden
    assert "telegram" in hidden  # the name of a service is not personal


def test_the_instruction_warning_survives_when_only_kept_results_are_saved(manager, model):
    a, b = {"kind": "must", "text": "Has sold software"}, {"kind": "must", "text": "Has used a CRM"}
    job_id = make_job(manager, [a])
    model.instructions_in_cv = True
    manager.post(f"/api/jobs/{job_id}/cvs", files=[("files", ("cv.pdf", BARE))])
    work(manager)
    model.instructions_in_cv = False
    manager.post(f"/api/jobs/{job_id}/approve", json={"rules": [b], "base_version": 1})
    work(manager)

    # Both rules together again: every result is kept, the newest one from the check that was not flagged.
    manager.post(f"/api/jobs/{job_id}/approve", json={"rules": [a, b], "base_version": 2})
    work(manager)

    [candidate] = listing(manager, job_id)["candidates"]
    assert any("instructions" in warning for warning in detail(manager, candidate["id"])["warnings"])
