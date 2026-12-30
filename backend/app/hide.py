"""Replaces personal details with markers such as [NAME_1], and puts them back.

Code finds emails, phone numbers, links, labelled lines (Age:, Address:, ...), titles and pronouns.
The AI is asked only for what code cannot find reliably: names, addresses, age and gender written freely.
"""

import re

# Only markers we made have this shape. The group keeps them when splitting.
MARKER = re.compile(r"(\[(?:EMAIL|LINK|PHONE|ADDRESS|NAME|BIRTH|GENDER|TITLE|PRONOUN)_\d+\])")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
LINK = re.compile(r"(?i)\b(?:https?://|www\.|linkedin\.com/|github\.com/)\S*[\w/]")
PHONE = re.compile(r"(?<![\w/])\+?\(?\d[\d \-().]{7,}\d(?![\w/])")
YEAR = re.compile(r"(?:19|20)\d\d")

LABELS = {
    "BIRTH": r"date of birth|d\.?o\.?b\.?|born on|age",
    "GENDER": r"gender|sex|marital status",
    "ADDRESS": r"(?:home |current |permanent )?address",
}
ANY_LABEL = "|".join(LABELS.values())
# The value after a label, up to a separator, the next label or the end of the line. Only the value is hidden.
LABELLED = {
    kind: re.compile(
        rf"(?im)\b(?:{label})[ \t]*[:\-–][ \t]*(?P<value>[^\n]+?)(?=[ \t]*(?:\||;|\b(?:{ANY_LABEL})[ \t]*[:\-–]|$))"
    )
    for kind, label in LABELS.items()
}
AGE_IN_A_SENTENCE = re.compile(r"(?i)\b(?:I am|aged)[ \t]+(?P<value>\d{2}(?:[ -]years?(?:[ -]old)?)?)\b")
GENDER_ON_ITS_OWN = re.compile(r"(?im)^[ \t]*(?P<value>male|female)[ \t]*$")
TITLE = re.compile(r"\b(?P<value>Mrs|Mr|Ms|Miss)\b(?=\.?[ \t]+[A-Z\[])")
PRONOUN = re.compile(r"(?i)\b(?:he|she|him|his|her|hers|himself|herself)\b")


# Contact lines such as "email | phone | Male | 29 years". A line is cut into pieces at these and at markers.
SEPARATOR = re.compile(r"([|;,•·●\t]|(?<=\s)[-–—](?=\s))")
_GENDER = r"(?P<gender>(?i:male|female)|M|F)"
_AGE = r"(?P<age>(?:1[6-9]|[2-6]\d)\s*(?i:years?|yrs?)(?:\s+(?i:old))?)"
PERSONAL_PIECE = re.compile(rf"\s*(?:{_GENDER}(?:\s+{_AGE.replace('age>', 'age1>')})?|{_AGE}(?:\s+{_GENDER.replace('gender>', 'gender2>')})?)\s*")


def _hide_in_contact_lines(text, marker):
    """A piece that is only a gender or an age is hidden when its line is clearly about the person."""
    lines = []
    for line in text.split("\n"):
        parts = [part for chunk in MARKER.split(line) for part in SEPARATOR.split(chunk)]
        found = {i: PERSONAL_PIECE.fullmatch(part) for i, part in enumerate(parts) if not MARKER.fullmatch(part)}
        found = {i: match for i, match in found.items() if match}

        has_gender = "[GENDER_" in line or any(m["gender"] or m["gender2"] for m in found.values())
        # "About the person": the line holds contact details, or both a gender and an age.
        has_age = any(m["age"] or m["age1"] for m in found.values())
        if has_gender and (MARKER.search(line) or has_age):
            for i, match in found.items():
                part = parts[i]
                for group, kind in (("age", "BIRTH"), ("age1", "BIRTH"), ("gender", "GENDER"), ("gender2", "GENDER")):
                    if match[group]:
                        part = re.sub(rf"(?<!\w){re.escape(match[group])}(?!\w)", marker(kind, match[group]), part, count=1)
                parts[i] = part
            line = "".join(parts)
        lines.append(line)
    return "\n".join(lines)


def _is_phone(found):
    digits = re.sub(r"\D", "", found)
    only_years = all(YEAR.fullmatch(group) for group in re.findall(r"\d+", found))
    return 9 <= len(digits) <= 15 and not only_years


def _spaced(value):
    """A pattern for `value` that allows any spacing or line break between its words."""
    return r"(?<!\w)" + r"\s+".join(map(re.escape, value.split())) + r"(?!\w)"


# Hiding one of these would change what a line says. Someone typing "Never Met" as their name must not remove it.
DENIALS = {"not", "no", "never", "cannot"}
KEPT_WORDS = {"not", "met", "unclear", "yes", "no", "never", "none", "and", "the", "have", "has", "can", "cannot"}


def safe_to_hide(typed):
    """Whether something a person typed about themselves can be hidden without rewriting the evidence."""
    return (bool(typed) and any(char.isalnum() for char in typed)  # punctuation alone identifies nobody
            and not set(re.findall(r"\w+", typed.lower())) <= KEPT_WORDS)


def hide(text, found):
    """Returns the hidden text and {marker: original}. `found` holds what the AI spotted."""
    markers, known, counts = {}, {}, {}

    def marker(kind, value):
        if (kind, value) not in known:
            counts[kind] = counts.get(kind, 0) + 1
            known[kind, value] = f"[{kind}_{counts[kind]}]"
            markers[known[kind, value]] = value
        return known[kind, value]

    def replace(pattern, kind, when=None):
        nonlocal text

        def swap(match):
            whole = match.group(0)
            if when and not when(whole):
                return whole
            if "value" not in match.re.groupindex:
                return marker(kind, whole)
            start, end = match.start("value") - match.start(), match.end("value") - match.start()
            # Part of the value may be hidden already. Hide whatever is still readable around those markers.
            pieces = MARKER.split(whole[start:end])
            for i in range(0, len(pieces), 2):  # the even pieces are the text between markers
                plain = pieces[i].strip(" ,.-")
                if plain and any(char.isalnum() for char in plain):
                    pieces[i] = pieces[i].replace(plain, marker(kind, plain))
            return whole[:start] + "".join(pieces) + whole[end:]

        text = pattern.sub(swap, text)

    replace(EMAIL, "EMAIL")
    replace(LINK, "LINK")
    replace(PHONE, "PHONE", when=_is_phone)

    # What the AI found, longest first. Very long "finds" are ignored: they would remove real evidence.
    for kind, key, longest in [("ADDRESS", "addresses", 200), ("NAME", "names", 80),
                               ("BIRTH", "birth_or_age", 60), ("GENDER", "gender", 60)]:
        for value in sorted(found.get(key, []), key=len, reverse=True):
            value = value.strip()
            if len(value) < 3 or len(value) > longest or (value.isdigit() and len(value) < 4):
                continue
            if kind == "GENDER" and value.lower() in ("male", "female"):
                continue  # "female ward" is work; the labelled and on-its-own patterns handle these
            if kind == "NAME" and DENIALS & set(re.findall(r"\w+", value.lower())):
                continue  # not hidden as a phrase, or "No, I do not" typed as a name would erase a denial
            replace(re.compile("(?i)" + _spaced(value)), kind)

    # First name and surname on their own. Only capitalised, so that "will" or "may" in a sentence stays.
    for name in found.get("names", []):
        if len(name) <= 80:
            for part in name.split():
                word = part.strip(".,").lower()
                if len(part.strip(".")) >= 3 and word not in KEPT_WORDS and any(char.isalnum() for char in word):
                    forms = {part.capitalize(), part.upper()}
                    if part[0].isupper():
                        forms.add(part)  # as written, for "McDonald" or "Min-Jung"
                    replace(re.compile("|".join(_spaced(f) for f in forms)), "NAME")

    for kind, pattern in LABELLED.items():
        replace(pattern, kind)
    replace(AGE_IN_A_SENTENCE, "BIRTH")
    replace(GENDER_ON_ITS_OWN, "GENDER")
    replace(TITLE, "TITLE")
    replace(PRONOUN, "PRONOUN")
    text = _hide_in_contact_lines(text, marker)
    return text, markers


def restore(text, markers):
    return re.sub(r"\[[A-Z]+_\d+\]", lambda match: markers.get(match.group(0), match.group(0)), text)


def readable(text, markers):
    """For the pages: names and pronouns are put back. Contact details, address, age and gender stay hidden,
    because there is no login and anyone with the site can open them."""
    back = ("[NAME_", "[TITLE_", "[PRONOUN_")
    return text and restore(text, {marker: value for marker, value in (markers or {}).items() if marker.startswith(back)})


def in_words(text):
    """"[ADDRESS_1]" as "(address hidden)", for a line of plain text."""
    return text and re.sub(r"\[([A-Z]+)_\d+\]", lambda match: f"({'age' if match[1] == 'BIRTH' else match[1].lower()} hidden)", text)


_NEUTRAL = {"he": "the candidate", "she": "the candidate", "him": "them", "his": "their", "hers": "theirs",
            "himself": "themselves", "herself": "themselves"}


def neutral(reason):
    """The AI is never told the gender, so a "she" in its reason is a guess. A stored reason must not hold one."""
    def swap(match):
        word = match[0].lower()
        # "her licence" is their licence, "asked her." is asked them.
        found = _NEUTRAL.get(word) or ("their" if re.match(r"\s+\w", reason[match.end():]) else "them")
        return found.capitalize() if match[0][0].isupper() else found
    return PRONOUN.sub(swap, reason)
