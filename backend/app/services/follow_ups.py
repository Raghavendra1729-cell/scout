"""The follow-up questions of the chat. The AI proposes one; code makes sure it is fair and does not give the answer away,
because no person reads it before the candidate does."""

import re
from typing import NamedTuple

from app.services import fairness, hide
from app.services.ai import prompts
from app.services.ai.client import ModelError

MAX_FOLLOW_UPS = 2  # for one question
MAX_IN_ONE_CHAT = 8  # so that a chat with many vague answers still ends
# Used instead of a follow-up that would give the answer away.
SAFE = ("Can you tell me a bit more about that?", "Is there an example you can give me?")

_NUMBER = re.compile(
    r"\d+|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|fifty|hundred|dozen)\b"
    r"|\b(?:at least|or more|minimum)\b|\b(?:a|an|one)\s+(?:year|month|week)\b")
_DIGITS = {word: str(number) for number, word in enumerate(
    "two three four five six seven eight nine ten eleven twelve".split(), 2)}
_PLAIN_WORDS = set(
    "a an the and or of in on at to for with from as is are was were be been being has have had having can could able "
    "any some not who what which that this these those their them they you your work worked working experience used "
    "use using holds hold done does did do more than least about into over under".split())


def _words(text):
    """Meaningful words, cut to their first five letters so that supervise and supervised match."""
    return {word[:5] for word in re.findall(r"[a-z]+", text.lower()) if len(word) > 2 and word not in _PLAIN_WORDS}


def _numbers(text):
    """Numbers and amounts, with "six" and "6" as the same."""
    return {_DIGITS.get(found, found) for found in _NUMBER.findall(text.lower())}


def gives_away(question, rule, main_question, answers):
    """Why this follow-up would tell the candidate what is wanted, or None.

    It may repeat what the candidate said, or what the approved main question already showed them."""
    seen = " ".join([main_question, *answers]).lower()
    if _numbers(question) - _numbers(seen):
        return "It named a number or an amount the candidate had not said."
    if (_words(question) & _words(rule)) - _words(seen):
        return "It used words from the rule that the candidate had not said."
    return None


class Choice(NamedTuple):
    """What to do with a proposed follow-up."""

    question: str | None = None  # what to ask, if anything
    reason: str | None = None  # why it is asked, for the hiring team
    action: str | None = None  # what happened to the AI's own question, if it was not used
    not_used: str | None = None
    why: str | None = None


def wanted(found, item, said):
    """Whether one more follow-up may be asked. `item` holds the messages about this rule, `said` the whole chat."""
    def asked(messages):
        return sum(1 for message in messages if message["follow_up_reason"])

    return found["follow_up"] and asked(item) < MAX_FOLLOW_UPS and asked(said) < MAX_IN_ONE_CHAT


def choose(model, found, rule, asked, used, also_asked):
    """`asked` is [(question, answer)] so far and `used` the follow-ups among them. `also_asked`: they asked something too."""
    question = " ".join(found["question"].translate(prompts.WRITTEN).split())[:500]
    reason = hide.neutral(found["reason"].strip())[:500]

    def drop(why):
        return Choice(action="follow-up not asked", not_used=question, why=why)

    if hide.MARKER.search(question):
        return drop("It contained a marker in place of a personal detail.")
    if unfair := fairness.code_check(question):
        return drop(unfair)
    leak = gives_away(question, rule["text"], rule["main_question"], [answer for _, answer in asked])
    if leak:
        # After their own question, "tell me more about that" would sound like it was about theirs.
        safe = rule["main_question"] if also_asked else SAFE[used % len(SAFE)]
        return Choice(safe, reason, "follow-up replaced", question, leak)
    try:
        refused = fairness.refused_by_ai(model, [question])
    except ModelError:
        return drop("The fairness check could not run.")
    return drop(refused[0]["why"]) if refused else Choice(question, reason)
