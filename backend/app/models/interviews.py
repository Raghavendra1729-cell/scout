"""The chats and their messages."""

from app.models import events

CANDIDATE = "Candidate"


def add(connection, candidate_id, version_id, rule_ids, job_id):
    connection.execute(
        """insert into interviews (candidate_id, rule_version_id, status, rule_ids, is_test)
           select %s, %s, 'invited', %s, is_sample from jobs where id = %s""", [candidate_id, version_id, rule_ids, job_id])


def latest(connection, candidate_id):
    return connection.execute(
        """select i.id, i.status, i.warning, c.invite_token from interviews i join candidates c on c.id = i.candidate_id
           where i.candidate_id = %s order by i.id desc limit 1""", [candidate_id]).fetchone()


def by_link(connection, token):
    return connection.execute(
        """select i.id, i.status, cardinality(i.rule_ids) as questions, j.title from candidates c
           join interviews i on i.candidate_id = c.id join jobs j on j.id = c.job_id
           where c.invite_token = %s order by i.id desc limit 1""", [token]).fetchone()


def lock(connection, interview_id):
    """The chat with what is needed to hide the person's details. Nobody else can change it until we have saved."""
    return connection.execute(
        """select i.*, c.job_id, c.name, c.markers, c.applicant_name, c.applicant_contact
           from interviews i join candidates c on c.id = i.candidate_id
           where i.id = %s for update of i""", [interview_id]).fetchone()


def start(connection, interview_id):
    connection.execute("update interviews set status = 'started', consent_at = now() where id = %s", [interview_id])


def set_status(connection, interview_id, status, warning=None):
    connection.execute("update interviews set status = %s, warning = %s where id = %s", [status, warning, interview_id])


def questions(connection, interview):
    return connection.execute("select id, text, main_question from rules where id = any(%s) order by id",
                              [interview["rule_ids"]]).fetchall()


def messages(connection, interview_id):
    return connection.execute("select * from messages where interview_id = %s order by id", [interview_id]).fetchall()


def all_messages(connection, candidate_id):
    """Of every chat with this person, oldest first."""
    return connection.execute(
        """select m.id, m.sender, m.text, m.follow_up_reason, m.created_at from messages m
           join interviews i on i.id = m.interview_id where i.candidate_id = %s order by m.id""", [candidate_id]).fetchall()


def say(connection, interview_id, rule_id, text, why=None):
    connection.execute(
        "insert into messages (interview_id, sender, text, rule_id, follow_up_reason) values (%s, 'scout', %s, %s, %s)",
        [interview_id, text, rule_id, why])


def reply(connection, interview_id, rule_id, text):
    connection.execute("insert into messages (interview_id, sender, text, rule_id) values (%s, 'candidate', %s, %s)",
                       [interview_id, text, rule_id])


def said_about(connection, candidate_id, rule_texts):
    """What the person wrote when asked about these rules, by their wording."""
    return [row["text"] for row in connection.execute(
        """select m.text from messages m join interviews i on i.id = m.interview_id join rules r on r.id = m.rule_id
           where i.candidate_id = %s and m.sender = 'candidate' and r.text = any(%s)""", [candidate_id, rule_texts])]


def rules_assessed(connection, candidate_id):
    """The wording of every rule in a chat whose answers were read."""
    return {row["text"] for row in connection.execute(
        """select r.text from interviews i join rules r on r.id = any(i.rule_ids)
           where i.candidate_id = %s and i.status = 'assessed'""", [candidate_id])}


def rules_asked(connection, candidate_id, until):
    """The wording of every rule that had been asked about at that time."""
    return {row["text"] for row in connection.execute(
        """select r.text from messages m join interviews i on i.id = m.interview_id join rules r on r.id = m.rule_id
           where i.candidate_id = %s and m.created_at <= %s""", [candidate_id, until])}


def person_warned(connection, candidate_id):
    return connection.execute("select 1 from interviews where candidate_id = %s and warning is not null limit 1",
                              [candidate_id]).fetchone() is not None


def event(connection, interview, action, actor=CANDIDATE, **more):
    events.write(connection, actor, action, job_id=interview["job_id"], candidate_id=interview["candidate_id"], **more)
