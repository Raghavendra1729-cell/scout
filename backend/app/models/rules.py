"""The rules of a job: one draft that is edited, and approved versions that never change."""

from psycopg.types.json import Jsonb


def versions(connection, job_id):
    """Every approved version with its rules, newest first."""
    found = connection.execute(
        "select id, number, approved_by, approved_at from rule_versions where job_id = %s order by number desc",
        [job_id]).fetchall()
    for version in found:
        version["rules"] = connection.execute(
            "select key, kind, text, main_question as question, ask_only as ask from rules"
            " where rule_version_id = %s order by id", [version.pop("id")]).fetchall()
    return found


def latest_version(connection, job_id):
    return connection.execute(
        "select id, number from rule_versions where job_id = %s order by number desc limit 1", [job_id]).fetchone()


def add_version(connection, job_id, number, actor, rules):
    version_id = connection.execute(
        "insert into rule_versions (job_id, number, approved_by) values (%s, %s, %s) returning id",
        [job_id, number, actor]).fetchone()["id"]
    for rule in rules:
        connection.execute(
            "insert into rules (rule_version_id, key, kind, text, main_question, ask_only) values (%s, %s, %s, %s, %s, %s)",
            [version_id, rule["key"], rule["kind"], rule["text"], rule["question"], rule["ask"]])


def of_version(connection, version_id):
    return connection.execute(
        "select id, kind, text, main_question, ask_only from rules where rule_version_id = %s order by id",
        [version_id]).fetchall()


def not_asked_yet(connection, version_id, candidate_id):
    """The rules with a main question that this person has not answered in a chat, by their wording."""
    return [row["id"] for row in connection.execute(
        """select r.id from rules r where r.rule_version_id = %s and r.main_question is not null
             and not exists (select 1 from results res join rules asked on asked.id = res.rule_id
                             where res.candidate_id = %s and res.source = 'chat' and asked.text = r.text)
           order by r.id""", [version_id, candidate_id])]


def with_question(connection, rule_ids):
    """Those of these rules that have a main question."""
    return {row["id"] for row in connection.execute(
        "select id from rules where id = any(%s) and main_question is not null", [rule_ids])}


def draft(connection, job_id):
    row = connection.execute("select rules from drafts where job_id = %s and kind = 'rules'", [job_id]).fetchone()
    return row["rules"] if row else []


def save_draft(connection, job_id, rules):
    connection.execute(
        """insert into drafts (job_id, kind, rules) values (%s, 'rules', %s)
           on conflict (job_id) where kind = 'rules' do update set rules = excluded.rules""", [job_id, Jsonb(rules)])
