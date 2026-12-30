"""Candidates: the person, their CV text, and the personal details that were hidden."""

from psycopg.types.json import Jsonb


def add(connection, job_id, file_path, file_name, text, warning, applicant=(None, None)):
    """`applicant` is the name and contact typed on the apply page."""
    return connection.execute(
        """insert into candidates (job_id, file_path, file_name, text, text_source, read_warning,
                                   applicant_name, applicant_contact)
           values (%s, %s, %s, %s, %s, %s, %s, %s) returning id""",
        [job_id, file_path, file_name, text, "file" if text else None, warning, *applicant]).fetchone()["id"]


def get(connection, candidate_id):
    """`markers` hold the real personal details: never send them to a page."""
    return connection.execute(
        """select c.id, c.job_id, j.title as job_title, j.is_sample, coalesce(c.applicant_name, c.name) as name,
                  c.applicant_contact as applied_contact, c.file_name, c.pasted_by, c.markers
           from candidates c join jobs j on j.id = c.job_id where c.id = %s""", [candidate_id]).fetchone()


def person(connection, candidate_id):
    """What is needed to hide this person's details."""
    return connection.execute(
        "select job_id, name, markers, applicant_name, applicant_contact from candidates where id = %s",
        [candidate_id]).fetchone()


def lock(connection, candidate_id):
    """The candidate with their job locked, so rules cannot be approved while we look and save."""
    return connection.execute(
        """select c.id, c.job_id, c.invite_token from candidates c join jobs j on j.id = c.job_id
           where c.id = %s for update of j""", [candidate_id]).fetchone()


def lock_for_letter(connection, candidate_id):
    return connection.execute(
        """select c.job_id, c.name, c.applicant_name, j.title from candidates c join jobs j on j.id = c.job_id
           where c.id = %s for update of c""", [candidate_id]).fetchone()


def to_check(connection, candidate_id):
    return connection.execute(
        """select c.job_id, c.text, c.read_warning, c.applicant_name, j.title
           from candidates c join jobs j on j.id = c.job_id where c.id = %s""", [candidate_id]).fetchone()


def in_job(connection, job_id):
    return connection.execute(
        """select id, coalesce(applicant_name, name) as name, file_name from candidates
           where job_id = %s order by id""", [job_id]).fetchall()


def job_of(connection, candidate_id):
    return connection.execute("select job_id from candidates where id = %s", [candidate_id]).fetchone()["job_id"]


def recent_files(connection, job_id, name, contact):
    """The files this person sent in the last minute."""
    return [row["file_path"] for row in connection.execute(
        """select file_path from candidates where job_id = %s and applicant_name = %s and applicant_contact = %s
             and created_at > now() - interval '1 minute'""", [job_id, name, contact])]


def set_pasted_text(connection, candidate_id, text, actor):
    connection.execute(
        "update candidates set text = %s, text_source = 'pasted', pasted_by = %s, read_warning = null where id = %s",
        [text, actor, candidate_id])


def set_invite_token(connection, candidate_id, token):
    connection.execute("update candidates set invite_token = %s where id = %s", [token, candidate_id])


def set_personal(connection, candidate_id, name, contact, markers):
    connection.execute("update candidates set name = %s, contact = %s, markers = %s where id = %s",
                       [name, contact, Jsonb(markers), candidate_id])


def copy_personal(connection, candidate_id, other_id):
    """From another candidate with the very same CV."""
    connection.execute(
        """update candidates c set name = e.name, contact = e.contact, markers = e.markers
           from candidates e where c.id = %s and e.id = %s""", [candidate_id, other_id])
