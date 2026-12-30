"""Hides one known person's details in a text written after the CV: a chat answer, a decision reason, a question."""

import re

from app.services import hide

LABELS = {"telegram", "insta", "instagram", "skype", "whatsapp", "phone", "mobile", "email", "mail", "gmail",
          "linkedin", "twitter", "signal", "contact", "number", "handle"}


def mask(person, text):
    """Hides what was hidden in the CV, and contact details, before an answer is sent to the AI."""
    # What they typed when applying is hidden as well: the CV may not say it.
    pieces = _identifiers(person.get("applicant_contact") or "")
    typed = person.get("applicant_name")
    if not hide.safe_to_hide(typed):
        typed = None
    known = {"NAME": [value for value in (person["name"], typed) if value],
             "ADDRESS": pieces, "BIRTH": [], "GENDER": []}
    for marker, value in (person["markers"] or {}).items():
        kind = marker[1:].rsplit("_", 1)[0]
        if kind in known:
            known[kind].append(value)
    return hide.hide(text, {"names": known["NAME"], "addresses": known["ADDRESS"],
                            "birth_or_age": known["BIRTH"], "gender": known["GENDER"]})


def _identifiers(contact):
    """Parts of a typed contact that are safe to hide. An ordinary word is left alone, or an applicant could
    type "not" and remove it from the evidence."""
    found = []
    if re.search(r"[@_\d]", contact) and hide.safe_to_hide(contact):
        found.append(contact)
    words = contact.split()
    if len(words) == 1 and len(contact) >= 3 and contact.lower() not in hide.KEPT_WORDS | LABELS:
        found.append(contact)  # one word typed as a contact is a handle
    after_label = False
    for part in re.split(r"[\s,;/|:=()\[\]<>]+", contact):
        part = part.strip(".-'\"")
        if len(part) >= 3 and part.lower() not in hide.KEPT_WORDS | LABELS:
            if after_label or re.search(r"[@_\d]|\w\.\w", part):
                found += [part, part.lstrip("@")]
        after_label = part.lower() in LABELS
    return found
