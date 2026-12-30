"""Rules with a quality word, such as "good written English". The expected outcomes were written before the run.
Asks the real model 4 times each, in about 15 seconds. From the repo, with the values of .env set:
    backend/.venv/bin/python scripts/quality_test/run.py"""

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "backend"))

from app.services.ai import prompts  # noqa: E402
from app.services.ai.client import Model  # noqa: E402

TODAY = "2026-12-30"
RULE = "Can write clear, polite emails without mistakes"
QUESTION = "How do you make sure your emails to customers are clear, polite and free of mistakes?"
CHAT = [
    ("met", "I write short emails, read them once before sending, and use a spell check. "
            "My saved replies at Basket Lane are used by the whole team"),
    ("met", "I wrote the refund replies our whole team copied at Bloom Box, and my lead checked them before we used them"),
    ("unclear", "My English is excellent and I am very polite"),
    ("unclear", "I write around 30 emails a day"),
    ("unclear", "Yes I can do that very well"),
    ("not_met", "I cannot write emails in English, I only speak on the phone"),
]
CV = [
    ("met", "Good written English", "WORK\nSupport executive | 2023 to present\n- Write the saved email replies that the whole team uses"),
    ("met", "Strong stock control", "WORK\nStore keeper | 2022 to present\n- Cut missing stock from 4 percent to 1 percent"),
    ("met", "Speaks Hindi", "LANGUAGES\nEnglish, Hindi"),
    ("met", "Speaks fluent Hindi", "LANGUAGES\nEnglish (fluent), Hindi (fluent)"),
    ("met", "Has used a help desk tool", "SKILLS\nZendesk, Excel"),
    ("unclear", "Good written English", "PROFILE\nExcellent communication skills, very good English.\nWORK\nDelivery rider, 2024 to present"),
    ("unclear", "Good written English", "WORK\nShop assistant | 2025 to present\nLANGUAGES\nHindi, some English"),
    ("unclear", "Strong stock control", "WORK\nCashier | 2022 to present\n- Took payments and closed the till"),
    ("not_met", "At least 3 years as a driver", "WORK\nDriver | June 2026 to present\nEDUCATION\nClass 12, May 2026"),
]


def judge(model, answer):
    text = prompts.judge_text(TODAY, [(RULE, None, [(QUESTION, answer)])], "Support executive, 2023 to present")
    return model.ask("judge chat", prompts.JUDGE, text, prompts.JUDGE_SHAPE, prompts.judge_ok(1))["results"][0]["outcome"]


def screen(model, rule, cv):
    text = prompts.screen_text("Any job", TODAY, [{"kind": "must", "text": rule}], cv)
    return model.ask("screen CV", prompts.SCREEN, text, prompts.SCREEN_SHAPE, prompts.screen_ok(1))["results"][0]["outcome"]


def main():
    model = Model(os.environ["LLM_BASE_URL"], os.environ["LLM_MODEL"], os.environ["LLM_API_KEY"], database_url="")
    model._record = lambda *args, **kwargs: None  # nothing is saved: there is no database here
    with ThreadPoolExecutor(12) as pool:
        runs = [(want, answer, [pool.submit(judge, model, answer) for _ in range(4)]) for want, answer in CHAT]
        runs += [(want, f"{rule} / {cv}", [pool.submit(screen, model, rule, cv) for _ in range(4)]) for want, rule, cv in CV]
        for want, about, calls in runs:
            got = [call.result() for call in calls]
            print("ok   " if set(got) == {want} else "WRONG", want.ljust(8), " ".join(got).ljust(32), about.replace("\n", " ")[:80])


main()
