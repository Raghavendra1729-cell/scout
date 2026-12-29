"""Checks waiting CVs in the background, a few at a time. The list of waiting work is in Postgres.

Each thread takes the oldest waiting check, does it, and takes the next. This relies on ONE app process.
"""

import logging
import threading

from app import db, screen

AT_A_TIME = 4
IDLE_SECONDS = 0.5
AFTER_ERROR_SECONDS = 3

log = logging.getLogger("scout")
_taking = threading.Lock()


def claim_next(database_url, mine=None):
    """Takes the next waiting check, or returns None. Returns (screening id, what screen.process needs).

    Its id is added to `mine`, the checks this process is working on right now."""
    with _taking:  # one thread at a time chooses, so no two can choose the same CV
        with db.connect(database_url) as connection:
            row = connection.execute(
                """select s.id from screenings s join candidates c on c.id = s.candidate_id
                   where s.status = 'waiting'
                     -- only the newest check of a candidate matters
                     and s.id = (select max(id) from screenings where candidate_id = s.candidate_id)
                     -- an identical CV being checked now: wait, then reuse its result
                     and not exists (
                         select 1 from screenings o join candidates oc on oc.id = o.candidate_id
                         where o.status = 'in progress' and o.rule_version_id = s.rule_version_id
                           and oc.job_id = c.job_id and oc.text = c.text)
                   order by s.id limit 1""").fetchone()
        if row is None:
            return None
        task = screen.claim(database_url, row["id"])
        if task and mine is not None:
            mine.add(row["id"])
    return (row["id"], task) if task else None


def recover(database_url, mine):
    """A check marked 'in progress' that no thread is working on was stranded, e.g. the database
    went away before the result or the failure could be saved. It goes back in the queue."""
    with _taking:
        screen.reset_interrupted(database_url, keep=mine)


def _do_one(state, mine):
    claimed = claim_next(state.database_url, mine)
    if claimed:
        try:
            screen.process(state.database_url, *claimed, state.model)
        finally:
            mine.discard(claimed[0])
    return claimed is not None


def drain(state):
    """Does everything waiting, in this thread."""
    mine = set()
    while _do_one(state, mine):
        pass


def start(state):
    """Starts the threads. Call the returned function to stop them."""
    stopping = threading.Event()
    mine = set()

    def loop():
        while not stopping.is_set():
            try:
                if _do_one(state, mine):
                    continue
                recover(state.database_url, mine)  # only when there is nothing else to do
                pause = IDLE_SECONDS
            except Exception as error:  # the database may be restarting: keep going
                log.error("worker: %s", type(error).__name__)
                pause = AFTER_ERROR_SECONDS
            stopping.wait(pause)

    # Daemon threads: a stopping server does not wait for an AI call. The check is picked up again at the next start.
    threads = [threading.Thread(target=loop, daemon=True) for _ in range(AT_A_TIME)]
    for thread in threads:
        thread.start()

    def stop():
        stopping.set()
        for thread in threads:
            thread.join(timeout=5)

    return stop
