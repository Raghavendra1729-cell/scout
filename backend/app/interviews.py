"""Reading and writing the rows of one chat, shared by the chat itself (chat.py) and its judging (answers.py)."""

from app import events

CANDIDATE = "Candidate"


def messages(connection, interview_id):
    return connection.execute("select * from messages where interview_id = %s order by id", [interview_id]).fetchall()


def lock(connection, interview_id):
    return connection.execute(
        """select i.*, c.job_id, c.name, c.markers, c.applicant_name, c.applicant_contact
           from interviews i join candidates c on c.id = i.candidate_id
           where i.id = %s for update of i""", [interview_id]).fetchone()


def questions(connection, interview):
    return connection.execute("select id, text, main_question from rules where id = any(%s) order by id",
                              [interview["rule_ids"]]).fetchall()


def say(connection, interview_id, rule_id, text, why=None):
    connection.execute(
        "insert into messages (interview_id, sender, text, rule_id, follow_up_reason) values (%s, 'scout', %s, %s, %s)",
        [interview_id, text, rule_id, why])


def event(connection, interview, action, actor=CANDIDATE, **more):
    events.write(connection, actor, action, job_id=interview["job_id"], candidate_id=interview["candidate_id"], **more)
