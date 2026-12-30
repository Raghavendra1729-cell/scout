"""Yes or no, by a person. A new decision is added; earlier ones stay."""


def add(connection, candidate_id, version_id, choice, reason, actor):
    connection.execute(
        "insert into decisions (candidate_id, rule_version_id, choice, reason, decided_by) values (%s, %s, %s, %s, %s)",
        [candidate_id, version_id, choice, reason, actor])


def of_candidate(connection, candidate_id):
    """Newest first."""
    return connection.execute(
        """select d.choice, d.reason, d.decided_by, d.created_at as decided_at, v.number as version
           from decisions d join rule_versions v on v.id = d.rule_version_id
           where d.candidate_id = %s order by d.id desc""", [candidate_id]).fetchall()


def latest(connection, candidate_id):
    return connection.execute(
        "select id, choice from decisions where candidate_id = %s order by id desc limit 1", [candidate_id]).fetchone()


def just_saved(connection, candidate_id, choice, reason, actor):
    """The same decision by the same person a moment ago: a double click."""
    return connection.execute(
        """select 1 from (select choice, reason, decided_by, created_at from decisions
                          where candidate_id = %s order by id desc limit 1) d
           where d.choice = %s and d.reason = %s and d.decided_by = %s and d.created_at > now() - interval '30 seconds'""",
        [candidate_id, choice, reason, actor]).fetchone() is not None
