"""Stands in for the AI: no network, no credits. It remembers what it was shown."""

from app.services.ai.client import ModelError


class FakeModel:
    name = "fake/model:test"
    provider = "test"

    def __init__(self):
        self.calls = []  # (purpose, text shown)
        self.personal = {"names": ["Meera Nair"], "addresses": [], "birth_or_age": [], "gender": []}
        self.answers = {}  # rule id -> (outcome, quote)
        self.instructions_in_cv = False
        self.fail = None  # a purpose that should fail, or "crash"
        self.questions = ["How many years of experience are needed?", "Are night shifts required?"]
        self.draft = {"rules": [{"kind": "must", "text": "Current nursing registration",
                                 "question": "Is your registration current?"}], "refused": []}
        self.unfair = ["family plans"]
        self.follow_up = None  # (question, reason) to always ask one
        self.advert = {"advert": "Sales executive wanted.", "outreach": "Hello, we are hiring."}
        self.adverts = []  # answers to give one after the other, before `advert`
        self.why = {"recorded": False, "answer": "", "used": []}  # "used" may hold words to find entries by
        self.asked = (False, True)  # did the candidate ask something, and did they also answer
        self.wants_person = False
        self.judged = {}  # rule id -> (outcome, quote), for the chat
        self.differs = set()
        self.cv_lines = {}  # rule id -> the CV line it contradicts
        self.instructions_in_chat = False

    def ask(self, purpose, system, user, schema, check):
        self.calls.append((purpose, user))
        if self.fail == "crash" and purpose != "check fairness":
            raise RuntimeError("something unexpected")
        if self.fail in (purpose, "all"):
            raise ModelError("The AI service did not answer. Try again.")

        if purpose == "job questions":
            answer = {"questions": self.questions}
        elif purpose == "draft rules":
            answer = self.draft
        elif purpose == "check fairness":
            # Refuses any numbered line that contains one of `unfair`.
            lines = [line.partition(".") for line in user.splitlines()]
            verdicts = []
            for number, _, text in lines:
                unfair = any(word in text for word in self.unfair)
                verdicts.append({"number": int(number), "fair": not unfair,
                                 "why": "It favours some groups." if unfair else ""})
            answer = {"verdicts": verdicts}
        elif purpose == "ask why":
            used = []
            for item in self.why["used"]:
                used += [item] if isinstance(item, int) else [
                    int(line.partition(".")[0]) for line in user.splitlines() if item in line and line[:1].isdigit()]
            answer = self.why | {"used": used}
        elif purpose == "advert":
            answer = self.adverts.pop(0) if self.adverts else self.advert
        elif purpose == "follow up":
            question, reason = self.follow_up or ("", "")
            answer = {"follow_up": bool(self.follow_up), "question": question, "reason": reason,
                      "candidate_asked": self.asked[0], "candidate_answered": self.asked[1],
                      "wants_person": self.wants_person}
        elif purpose == "judge chat":
            results = []
            for line in user.splitlines():
                rule_id = line.partition(":")[0]
                if rule_id[:1] == "R" and rule_id[1:].isdigit():
                    outcome, quote = self.judged.get(rule_id, ("unclear", ""))
                    results.append({"rule_id": rule_id, "reason": f"Said about {rule_id}.", "quote": quote,
                                    "outcome": outcome, "differs_from_cv": rule_id in self.differs, "cv_line": self.cv_lines.get(rule_id, "")})
            answer = {"results": results, "contains_instructions": self.instructions_in_chat}
        elif purpose == "check reason":
            unfair = any(word in user for word in self.unfair)
            answer = {"fair": not unfair, "why": "It judges something that is not part of the job." if unfair else ""}
        elif purpose == "find personal details":
            answer = self.personal
        else:
            results = []
            for line in user.splitlines():
                rule_id = line.partition(":")[0]
                if rule_id[:1] == "R" and rule_id[1:].isdigit():
                    outcome, quote = self.answers.get(rule_id, ("unclear", ""))
                    results.append({"rule_id": rule_id, "reason": f"Reason for {rule_id}.",
                                    "quote": quote, "outcome": outcome})
            answer = {"results": results, "contains_instructions": self.instructions_in_cv}
        assert check(answer)
        return answer

    def shown(self, purpose):
        return [text for name, text in self.calls if name == purpose]
