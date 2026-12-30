"""The offer and the rejection: fixed templates, no AI.

So a salary, date or term can only be what the manager typed, and the private decision reason
never goes into a letter. Scout drafts; a person approves and sends."""

from app.models import decisions, drafts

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
    letter = drafts.letter(connection, candidate_id)
    if letter:
        letter["out_of_date"] = not letter["sent_by"] and letter["kind"] != kind_for(decisions.latest(connection, candidate_id))
    return letter


def kind_for(decision):
    return decision and KINDS[decision["choice"]]
