"""Is the AI's quote really in the CV? Spaces, line breaks and the style of quote marks and dashes are ignored, nothing else is."""

import re

MIN_LENGTH = 8  # not counting spaces; anything shorter proves nothing on its own
# One character for one, so that every place in the text stays the same.
PLAIN = str.maketrans("\u2018\u2019\u201c\u201d\u2010\u2011\u2012\u2013\u2014", "''\"\"-----")
BETWEEN_ITEMS = re.compile(r"[,;:|/()\u2022\u00b7]")


def find(quote, text):
    """The matching part of `text`, exactly as it is written there, or None."""
    wanted = "".join(quote.translate(PLAIN).split())
    if len(wanted) < MIN_LENGTH:
        return None

    positions = [i for i, char in enumerate(text) if not char.isspace()]
    start = "".join(text[i] for i in positions).translate(PLAIN).find(wanted)
    if start < 0:
        return None
    return text[positions[start] : positions[start + len(wanted) - 1] + 1]


def find_in_cv(quote, text):
    """Like `find`, but a short word such as "Python" also counts if it is an item of its own in a list.
    Then the whole line is given back, because one word alone shows the reader too little."""
    word = quote.translate(PLAIN).strip(" .")
    if len("".join(word.split())) >= MIN_LENGTH:
        return find(quote, text)
    if "[" in word or not any(char.isalpha() for char in word):  # a marker or a bare number is no proof
        return None
    for line in text.splitlines():
        if word in (item.strip(" .-*") for item in BETWEEN_ITEMS.split(line.translate(PLAIN))):
            return line.strip()
    return None
