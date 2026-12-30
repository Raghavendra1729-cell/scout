"""Is the AI's quote really in the CV? Spaces and line breaks are ignored, nothing else is."""

MIN_LENGTH = 8  # not counting spaces; anything shorter proves nothing


def find(quote, text):
    """The matching part of `text`, exactly as it is written there, or None."""
    wanted = "".join(quote.split())
    if len(wanted) < MIN_LENGTH:
        return None

    positions = [i for i, char in enumerate(text) if not char.isspace()]
    start = "".join(text[i] for i in positions).find(wanted)
    if start < 0:
        return None
    return text[positions[start] : positions[start + len(wanted) - 1] + 1]
