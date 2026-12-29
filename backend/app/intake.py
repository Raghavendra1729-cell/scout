"""Scout's questions about a new job, and its first draft of the rules. The manager approves; Scout never does."""

import re

from app import fairness
from app.ai import prompts

MAX_QUESTIONS = 3
MAX_RULES = 30


def questions(model, job):
    answer = model.ask("job questions", prompts.QUESTIONS, prompts.job_text(job["title"], job["description"]),
                       prompts.QUESTIONS_SHAPE, prompts.questions_ok)
    return [question.strip() for question in answer["questions"]][:MAX_QUESTIONS]


def draft(model, job, asked, answers):
    """Returns (rules, refused). Anything unfair is taken out, whoever asked for it."""
    answered = list(zip(asked, answers))
    answer = model.ask("draft rules", prompts.DRAFT, prompts.job_text(job["title"], job["description"], answered),
                       prompts.DRAFT_SHAPE, prompts.draft_ok)
    refused = [{"text": item["text"].strip().translate(prompts.WRITTEN), "why": item["why"].strip()}
               for item in answer["refused"]]

    rules = []
    for rule in answer["rules"][:MAX_RULES]:
        text, question = (" ".join(value.translate(prompts.WRITTEN).split())[:500]
                          for value in (rule["text"], rule["question"]))
        unfair = fairness.refused_by_code([text, question])
        if unfair:
            refused += unfair
        else:
            ask = bool(rule.get("ask_in_interview", rule.get("ask"))) and bool(question)
            rules.append({"kind": rule["kind"], "text": text, "question": question or None, "ask": ask})

    # The plain wording is also looked for in what the manager wrote, so it is caught even if the AI says nothing.
    written = re.split(r"(?<=[.!?])\s+|\n+", "\n".join([job["description"], *answers]))
    for item in fairness.refused_by_code(sentence.strip()[:500] for sentence in written if sentence.strip()):
        if not any(earlier["text"].lower() in item["text"].lower() for earlier in refused):
            refused.append(item)
    return rules, refused
