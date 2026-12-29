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


def _is_phone(found):
    digits = re.sub(r"\D", "", found)
    only_years = all(YEAR.fullmatch(group) for group in re.findall(r"\d+", found))
    return 9 <= len(digits) <= 15 and not only_years


def _spaced(value):
    """A pattern for `value` that allows any spacing or line break between its words."""
    return r"(?<!\w)" + r"\s+".join(map(re.escape, value.split())) + r"(?!\w)"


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
            replace(re.compile("(?i)" + _spaced(value)), kind)

    # First name and surname on their own. Only capitalised, so that "will" or "may" in a sentence stays.
    for name in found.get("names", []):
        if len(name) <= 80:
            for part in name.split():
                if len(part.strip(".")) >= 3:
                    forms = {part.capitalize(), part.upper()}
                    replace(re.compile("|".join(_spaced(f) for f in forms)), "NAME")

    for kind, pattern in LABELLED.items():
        replace(pattern, kind)
    replace(AGE_IN_A_SENTENCE, "BIRTH")
    replace(GENDER_ON_ITS_OWN, "GENDER")
    replace(TITLE, "TITLE")
    replace(PRONOUN, "PRONOUN")
    return text, markers


def restore(text, markers):
    return re.sub(r"\[[A-Z]+_\d+\]", lambda match: markers.get(match.group(0), match.group(0)), text)
