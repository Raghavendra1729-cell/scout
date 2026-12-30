"""What was found for each rule, from the CV, the chat or the manager. Rows are only ever added."""


def add_from_cv(connection, candidate_id, screening_id, rule_id, found, carried_from=None):
    """`carried_from`: the first result this one is a copy of, when the rule and the CV did not change."""
    connection.execute(
        """insert into results (candidate_id, rule_id, outcome, quote, hidden_quote, reason, flag,
                                source, screening_id, set_by, carried_from)
           values (%s, %s, %s, %s, %s, %s, %s, 'cv', %s, 'Scout', %s)""",
        [candidate_id, rule_id, found["outcome"], found["quote"], found["hidden_quote"], found["reason"],
         found["flag"], screening_id, carried_from])


def add_from_chat(connection, candidate_id, screening_id, found):
    connection.execute(
        """insert into results (candidate_id, rule_id, outcome, quote, reason, flag, source,
                                screening_id, message_id, differs, set_by)
           values (%s, %s, %s, %s, %s, %s, 'chat', %s, %s, %s, 'Scout')""",
        [candidate_id, found["rule_id"], found["outcome"], found["quote"], found["reason"], found["flag"],
         screening_id, found["message_id"], found["differs"]])


def add_from_manager(connection, candidate_id, screening_id, rule_id, outcome, reason, actor):
    connection.execute(
        """insert into results (candidate_id, rule_id, outcome, reason, source, screening_id, set_by)
           values (%s, %s, %s, %s, 'manager', %s, %s)""",
        [candidate_id, rule_id, outcome, reason, screening_id, actor])


def of_check(connection, screening_id):
    """What one check of the CV found, with the rules version it was first found for if it was kept."""
    return connection.execute(
        """select res.*, c.markers, r.kind, r.text as rule, case when v.number < mine.number then v.number end as kept_from
           from rules r join results res on res.rule_id = r.id and res.screening_id = %s and res.source = 'cv'
           join rule_versions mine on mine.id = r.rule_version_id
           join candidates c on c.id = res.candidate_id
           left join results first on first.id = res.carried_from
           left join screenings s on s.id = first.screening_id
           left join rule_versions v on v.id = s.rule_version_id
           order by r.id""", [screening_id]).fetchall()


def after_cv(connection, candidate_id, until=None):
    """Results from the chat and the manager, oldest first. `until`: only what was known at that time."""
    return connection.execute(
        """select res.*, r.text as rule from results res join rules r on r.id = res.rule_id
           where res.candidate_id = %s and res.source in ('chat', 'manager')
             and (%s::timestamptz is null or res.created_at <= %s) order by res.id""", [candidate_id, until, until]).fetchall()


def of_chat(connection, interview_id):
    return connection.execute(
        """select r.kind, r.text as rule, res.outcome, res.reason, res.quote, res.flag
           from messages m join results res on res.message_id = m.id or (res.message_id is null and res.rule_id = m.rule_id
                and res.candidate_id = (select candidate_id from interviews where id = m.interview_id))
           join rules r on r.id = res.rule_id
           where m.interview_id = %s and res.source = 'chat'
           group by res.id, r.id order by r.id""", [interview_id]).fetchall()


def of_candidate(connection, candidate_id):
    """Every result there ever was, oldest first, with its rule and rules version."""
    return connection.execute(
        """select res.*, r.text as rule, r.kind, v.number as version, c.markers from results res
           join candidates c on c.id = res.candidate_id
           join rules r on r.id = res.rule_id join rule_versions v on v.id = r.rule_version_id
           where res.candidate_id = %s order by res.id""", [candidate_id]).fetchall()


def cv_said(connection, candidate_id, rule_text):
    """What the CV check said about a rule, by its wording."""
    return connection.execute(
        """select res.outcome, res.hidden_quote from results res join rules r on r.id = res.rule_id
           where res.candidate_id = %s and res.source = 'cv' and r.text = %s order by res.id desc limit 1""",
        [candidate_id, rule_text]).fetchone()


def earlier(connection, candidate, candidate_id, rule_text):
    """The saved CV result for this exact rule wording and this exact CV text, if there is one.
    An unchanged rule keeps its answer: asking again could give a different one for no reason."""
    return connection.execute(
        """select res.*, s.id as from_screening, s.candidate_id as from_candidate
           from results res
           join rules r on r.id = res.rule_id
           join screenings s on s.id = res.screening_id
           join candidates c on c.id = s.candidate_id
           where res.source = 'cv' and s.status = 'done' and c.job_id = %s and c.text = %s and r.text = %s
           order by (s.candidate_id = %s) desc, res.id desc limit 1""",
        [candidate["job_id"], candidate["text"], rule_text, candidate_id]).fetchone()


def newest_id(connection, candidate_id):
    return connection.execute(
        "select coalesce(max(id), 0) as id from results where candidate_id = %s", [candidate_id]).fetchone()["id"]
