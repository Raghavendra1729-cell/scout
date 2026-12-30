"""Scout's questions about a new job, and its first draft of the rules. The manager approves; Scout never does."""

import re

from app.services import fairness
from app.services.ai import prompts

MAX_QUESTIONS = 3
MAX_RULES = 30
# Headings of a job description, with nothing after them.
HEADING = re.compile(
    r"(?i)(?:about(?: (?:us|you|the \w+(?: \w+)?))?|who we (?:are|want|need)|(?:key |main |your )?(?:responsibilities|duties)"
    r"|the role|what you(?:'ll| will)? (?:do|bring|need|get)|what we offer|we offer"
    r"|(?:key |job )?(?:requirements|qualifications|skills)|(?:must|nice|good)[ -](?:to[ -])?haves?"
    r"|preferred|we (?:would |'d )?prefer|desirable|essential|benefits|perks|pay|salary|location|how to apply|job (?:description|summary|purpose))\W*")
# Characters. A shorter line was ended on purpose, a longer one may only have run out of paper.
WRAPPED = 50


def questions(model, job):
    answer = model.ask("job questions", prompts.QUESTIONS, prompts.job_text(job["title"], job["description"]),
                       prompts.QUESTIONS_SHAPE, prompts.questions_ok)
    return [question.strip() for question in answer["questions"]][:MAX_QUESTIONS]


def draft(model, job, asked, answers):
    """Returns (rules, refused, left out). Anything unfair is taken out, whoever asked for it."""
    answered = list(zip(asked, answers))
    lines = split_lines(job["description"], answered)
    answer = model.ask("draft rules", prompts.DRAFT, prompts.draft_text(job["title"], lines),
                       prompts.DRAFT_SHAPE, prompts.draft_ok)
    refused, left_out = ([{"text": item["text"].strip().translate(prompts.WRITTEN), "why": item["why"].strip()}
                          for item in answer.get(key, [])] for key in ("refused", "left_out"))

    rules, used = [], set()
    for rule in answer["rules"][:MAX_RULES]:
        text, question = (" ".join(value.translate(prompts.WRITTEN).split())[:500]
                          for value in (rule["text"], rule["question"]))
        unfair = fairness.refused_by_code([text, question])
        if unfair:
            refused += unfair
        else:
            ask = bool(rule.get("ask_in_interview", rule.get("ask"))) and bool(question)
            rules.append({"kind": rule["kind"], "text": text, "question": question or None, "ask": ask})
            used.update(rule.get("lines", []))

    # The plain wording is also looked for in what the manager wrote, so it is caught even if the AI says nothing.
    for item in fairness.refused_by_code(lines):
        if not any(earlier["text"].lower() in item["text"].lower() for earlier in refused):
            refused.append(item)
    # A scrap such as "Nice to have:" or "We need a sales executive with" asks for nothing.
    left_out = [item for item in left_out if key_words(item["text"]) - key_words(job["title"])
                and not HEADING.fullmatch(item["text"].strip())]
    left_out += _missed(job["title"], lines, rules, used, refused + left_out)
    in_a_rule = {lines[number - 1] for number in used if 0 < number <= len(lines)}
    return rules, refused, _answers_once(left_out, answered, rules, in_a_rule)


def _unwrap(description):
    """Joins a line that a PDF only broke because the page ended there: it is long, has no full stop,
    and the next one goes on in small letters."""
    joined = []
    for line in description.splitlines():
        line = line.strip()
        if joined and len(joined[-1]) >= WRAPPED and joined[-1][-1] not in ".!?:;" and line[:1].islower():
            joined[-1] += f" {line}"
        else:
            joined.append(line)
    return "\n".join(joined)


def _said(question, answer):
    return f"{question} {' '.join(answer.split())}"


def split_lines(description, answered):
    """What the manager wrote, one sentence at a time. An answer keeps its question, or "yes" would mean nothing."""
    lines = [line.strip(" \t-*•·") for line in re.split(r"(?<=[.!?])\s+|\n+", _unwrap(description))]
    lines += [_said(question, answer) for question, answer in answered if answer.strip()]
    return [line for line in lines if any(char.isalnum() for char in line)]


# Words that ask for nothing by themselves.
_FILLER = set("""a an the and or of in on at to for from with as by is are be been being have has had must should will would can
    could may we our us you your they their who that this these those it its if not no only also any all some very
    want wants wanted need needs needed looking look someone somebody person people candidate candidates applicant
    applicants prefer preferred required requirement please ideally ideal plus role job nice
    yes no ok okay fine good count counts matter matters accept acceptable before after""".split())


def key_words(text):
    """The words that carry meaning, cut to five letters so that lead, leads and leading are close to the same."""
    return {word[:5] for word in re.findall(r"\w+", text.lower()) if word not in _FILLER and len(word) > 1}


def _answers_once(left_out, answered, rules, in_a_rule):
    """Scout's own questions are not lines of the job. The manager's answer is shown instead, once,
    if the rules do not cover it."""
    in_rules = key_words(" ".join(f"{rule['text']} {rule['question'] or ''}" for rule in rules))
    kept, seen = [], set()
    for item in left_out:
        text = " ".join(item["text"].lower().split())
        found = next(((question, answer) for question, answer in answered
                      if text.startswith(" ".join(question.lower().split()))), None)
        if found is None:
            kept.append(item)
        elif found not in seen and _said(*found) not in in_a_rule and key_words(found[1]) - in_rules:
            kept.append({"text": " ".join(found[1].split()),
                         "why": f"Your answer to \"{found[0]}\" has no rule of its own. Add it if the job needs it."})
        seen.add(found)
    return kept


def _missed(title, lines, rules, used, explained):
    """The AI must say what became of every line. Code checks that it did: what it skipped is shown as well."""
    in_rules = key_words(" ".join([title, *(f"{rule['text']} {rule['question'] or ''}" for rule in rules)]))
    missed = []
    for number, line in enumerate(lines, 1):
        plain = " ".join(line.lower().split())
        quoted = [" ".join(item["text"].lower().split()).strip(" .") for item in explained]
        if not key_words(line) - key_words(title):
            continue  # the title again
        if line.endswith(":") or HEADING.fullmatch(line) or any(plain.strip(" .") in quote for quote in quoted):
            continue  # a heading, or explained as a whole
        parts = [quote for quote in quoted if quote and quote in plain]
        if number in used and not parts:
            continue
        for part in parts:
            plain = plain.replace(part, " ")
        if key_words(plain) - in_rules or (not parts and number not in used):
            why = "Scout used or refused only part of this line." if parts else "Scout did not say what it did with this line."
            missed.append({"text": line, "why": f"{why} Add it if the job needs it."})
    return missed
