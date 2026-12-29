"""Stands in for the AI: no network, no credits. It remembers what it was shown."""

from app.ai.client import ModelError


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

    def ask(self, purpose, system, user, schema, check):
        self.calls.append((purpose, user))
        if self.fail == "crash" and purpose != "check fairness":
            raise RuntimeError("something unexpected")
        if self.fail == purpose:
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
