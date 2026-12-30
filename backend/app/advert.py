"""Writes the advert and the outreach message. The AI words them; code decides which facts it is given and checks
that no refused demand and no number of its own comes back."""

import re

from app import fairness
from app.ai import prompts
from app.intake import key_words, split_lines


def write(model, job, rules, refused):
    """`refused` are the demands Scout refused for this job, in the manager's words."""
    given = facts(job, refused)
    words = _ask(model, job["title"], rules, given)
    if given and problem(words, job["title"], rules, given, refused):
        words = _ask(model, job["title"], rules, [])  # safe, only shorter: without the description nothing can come back
    return words


def facts(job, refused):
    """The job description in small pieces, without any piece that holds something refused."""
    intake = job["intake"] or {}
    lines = split_lines(job["description"], zip(intake.get("questions", []), intake.get("answers", [])))
    pieces = [piece.strip() for line in lines for piece in re.split(r"[,;](?=\s)", line)]
    return [piece for piece in pieces if piece and not _unfair(piece, refused)]


def _unfair(piece, refused):
    if fairness.code_check(piece):
        return True
    return any(_holds(piece, text) or " ".join(piece.lower().split()) in text.lower() for text in refused)


def _holds(text, demand, allowed=frozenset()):
    """Whether every meaningful word of the demand, except those the rules use themselves, is in the text."""
    words = key_words(demand) - allowed
    return bool(words) and words <= key_words(text)


def problem(words, title, rules, given, refused):
    """Why this advert cannot be used, or None."""
    source = " ".join([title, *(rule["text"] for rule in rules)])
    text = "\n".join(words.values())
    if any(_holds(line, demand, key_words(source)) for line in text.splitlines() for demand in refused):
        return "It repeats something that was refused."
    if _numbers(text) - _numbers(" ".join([source, *given])):
        return "It holds a number that is not in the job description."
    return None


def _numbers(text):
    """18,000 and 18000 are the same, and so are 6 and 6:00."""
    return {number.lstrip("0") for number in re.findall(r"\d+", re.sub(r"(?<=\d),(?=\d)", "", text))} - {""}


def _ask(model, title, rules, given):
    words = model.ask("advert", prompts.ADVERT, prompts.advert_text(title, rules, given),
                      prompts.ADVERT_SHAPE, prompts.advert_ok)
    return {key: words[key].strip().translate(prompts.WRITTEN) for key in ("advert", "outreach")}


def current(connection, job_id):
    """The approved advert and outreach message, or None."""
    found = {row["kind"]: row for row in connection.execute(
        """select distinct on (kind) kind, text, approved_by, terms from drafts
           where job_id = %s and kind in ('advert', 'outreach') order by kind, id desc""", [job_id])}
    if "advert" not in found:
        return None
    token = connection.execute("select apply_token from jobs where id = %s", [job_id]).fetchone()["apply_token"]
    return {"advert": found["advert"]["text"], "outreach": found["outreach"]["text"],
            "approved_by": found["advert"]["approved_by"], "rules_version": found["advert"]["terms"]["rules_version"],
            "apply_path": f"/apply/{token}"}
