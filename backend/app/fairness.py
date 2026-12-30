"""Refuses unfair rules. Code catches the plain wording every time; the AI is asked about indirect wording."""

import re
import unicodedata

from app import db, events
from app.ai import prompts

AGE = "It limits who can apply by age. Say what the job needs instead, such as years of experience."
YOUTH = "It asks for young people, which shuts out others by age. Say what the person must be able to do."
GENDER = "It chooses by sex or gender. Say what the work needs, which people of any gender can show."
DIGITAL = "\"Digital native\" means young. Name the tools or skills the job uses instead."
NATIVE = "It favours people by where they were born. Say how well they need to speak or write instead."
GRADUATE = "It mostly rules out older applicants. Say \"entry level\" or the knowledge needed."
FAMILY = "It chooses by marriage, pregnancy or family, which has nothing to do with doing the job."
BELIEF = "It chooses by religion or caste, which has nothing to do with doing the job."
LOOKS = "It judges how a person looks, not what they can do."
LOOKALIKE = "It mixes look-alike letters from another alphabet, so it cannot be checked. Type it again."

_SEX = r"(?:male|female|man|woman|men|women|males|females|boys|girls|lady|ladies|gentleman|gentlemen)"
_NOT_WORK = r"(?!\s*(?:patients?|wards?|residents?|students?|customers?|clients?|clothing|and (?:male|female)))"
_FAITH = r"(?:christian|hindu|muslim|sikh|jewish|buddhist|jain|catholic)"

PATTERNS = [
    (AGE, r"\b(?:under|below|younger than|not older than)\s+[1-6]\d\b(?=\s*(?:$|[.,;?)]|only\b|years? (?:old|of age)|in age))"),
    (AGE, r"\baged?\b\s*:?\s*[1-6]\d\s*(?:-|–|to|and)\s*[1-6]\d\b"),
    (AGE, r"\b[1-6]\d\s*(?:-|–|to|and)\s*[1-6]\d\s*(?:years|yrs) (?:old|of age)"),
    (AGE, r"\b(?:max(?:imum)?\.? age|age limit|upper age)\b"),
    (YOUTH, r"\byoung(?:er)? and (?:energetic|dynamic|enthusiastic|vibrant|fresh|driven)\b|\byouthful\b"),
    (YOUTH, r"\byoung(?:er)? (?:candidates?|professionals?|applicants?|persons?|man|woman|men|women|team members?)\b"),
    (YOUTH, r"\b(?:someone|must be|should be|looking for) (?:a )?young\b"),
    (GENDER, rf"\b{_SEX} (?:candidates? |applicants? )?(?:preferred|only|required)\b"),
    (GENDER, r"\b(?:male|female) (?:candidates?|applicants?)\b"),
    (GENDER, rf"\b(?:preferably|only|must be|should be|looking for) (?:an? )?{_SEX}\b{_NOT_WORK}"),
    (DIGITAL, r"\bdigital[ -]natives?\b"),
    (NATIVE, r"\bnative[ -](?:[a-z]+[ -])?speakers?\b|\bmother[ -]tongue\b"),
    (NATIVE, r"\bnative (?:english|hindi|french|german|spanish|arabic|mandarin)\b"),
    (GRADUATE, r"\b(?:recent|fresh) (?:college |university )?graduates?\b"),
    (FAMILY, r"\bunmarried\b|\bchildless\b|\bnot (?:be )?pregnant\b|\b(?:married|single) (?:candidates?|applicants?|only|preferred)\b"),
    (BELIEF, rf"\b{_FAITH}s? (?:only|preferred|candidates?|applicants?|values)\b"),
    (BELIEF, r"\b(?:upper|lower)[ -]caste\b|\bcaste (?:only|preferred)\b"),
    (LOOKS, r"\bgood[ -]looking\b|\b(?:attractive|pleasing) (?:appearance|personality|candidate)\b"),
]


def _mixes_alphabets(word):
    """Latin letters mixed with Cyrillic or Greek look-alikes. The micro sign is left alone: it is a unit."""
    scripts = {unicodedata.name(c, "").split()[0] for c in word if c.isalpha() and c not in "\u00b5\u03bc"}
    return "LATIN" in scripts and bool(scripts & {"CYRILLIC", "GREEK"})

REFUSED = "Scout will not use some of this wording. Change it and try again."


def code_check(text):
    """Why this wording is unfair, or None."""
    # Lower case, one space between words, and without invisible characters.
    plain = "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf")
    plain = " ".join(plain.lower().split())
    if any(map(_mixes_alphabets, plain.split())):
        return LOOKALIKE
    return next((why for why, pattern in PATTERNS if re.search(pattern, plain)), None)


# A candidate who cannot do something for one of these reasons may have a right to be met halfway.
_PROTECTED = re.compile(r"(?i)\b(?:church|mosque|masjid|temple|gurdwara|synagogue|pray(?:er|ers|ing)?|namaz|sabbath|religio\w+|ramadan|ramzan"
                        r"|pregnan\w+|maternity|paternity|breastfeed\w*|disab\w+|wheelchair|epilep\w+|diabet\w+|surgery|illness"
                        r"|child ?care|my (?:kids?|child|children|son|daughter|baby))\b")


def protected_reason(text):
    return bool(_PROTECTED.search(text))


def refused_by_code(texts):
    return [{"text": text, "why": why} for text in texts if (why := code_check(text))]


def refused_by_ai(model, texts):
    if not texts:
        return []
    answer = model.ask("check fairness", prompts.CHECK_FAIRNESS, prompts.numbered(texts),
                       prompts.FAIRNESS_SHAPE, prompts.fairness_ok(len(texts)))
    return [{"text": texts[verdict["number"] - 1], "why": verdict["why"].strip()}
            for verdict in answer["verdicts"] if verdict["fair"] is not True]


def record(database_url, actor, job_id, refused):
    """In its own transaction, so a refusal is on record although nothing else was saved."""
    with db.connect(database_url) as connection:
        for item in refused:
            events.write(connection, actor, "rule refused", job_id=job_id,
                         details={"text": item["text"]}, why=item["why"])


def check_reason(model, reason, hidden):
    """Why a decision reason looks unfair, or None. Raises ModelError if the AI cannot be asked."""
    why = code_check(reason)
    if why:
        return why
    # Only the text with names and contact details hidden is sent out.
    answer = model.ask("check reason", prompts.CHECK_REASON, prompts.reason_text(hidden),
                       prompts.REASON_SHAPE, prompts.reason_ok)
    return None if answer["fair"] else answer["why"].strip()
