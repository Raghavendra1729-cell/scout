"""The offer and the rejection: fixed templates, no AI.

So a salary, date or term can only be what the manager typed, and the private decision reason
never goes into a letter. Scout drafts; a person approves and sends."""

BLANK = "__________"
KINDS = {"yes": "offer", "no": "rejection"}


def offer(job_title, name, sender, company, salary, start_date, terms):
    return f"""Dear {name},

We are pleased to offer you the position of {job_title} at {company or BLANK}.

Salary: {salary or BLANK}
Start date: {start_date or BLANK}
Other terms: {terms or BLANK}

Please reply to tell us whether you accept.

Kind regards,
{sender}"""


def rejection(job_title, name, sender):
    return f"""Dear {name},

Thank you for applying for the position of {job_title}. We have decided not to take your application further.

We wish you well in your search.

Kind regards,
{sender}"""


def latest(connection, candidate_id):
    """The newest offer or rejection for a candidate, and whether the decision has since changed."""
    letter = connection.execute(
        """select id, kind, text, approved_by, approved_at, sent_by, sent_at from drafts
           where candidate_id = %s and kind in ('offer', 'rejection') order by id desc limit 1""",
        [candidate_id]).fetchone()
    if letter:
        letter["out_of_date"] = not letter["sent_by"] and letter["kind"] != KINDS.get(choice(connection, candidate_id))
    return letter


def choice(connection, candidate_id):
    row = connection.execute(
        "select choice from decisions where candidate_id = %s order by id desc limit 1", [candidate_id]).fetchone()
    return row and row["choice"]
