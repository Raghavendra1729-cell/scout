"""The ONLY file that calls the model."""

import json
import time
import urllib.error
import urllib.request

from app import db

ATTEMPTS = 2
TIMEOUT_SECONDS = 90
# A candidate is waiting for these, and the chat goes on without them: one short try only.
QUICK, QUICK_SECONDS = {"follow up"}, 30
# Room for the answer and for the model's hidden thinking before it. Drafting rules has used up to 11,500.
MAX_TOKENS = 16000


class ModelError(Exception):
    """The call failed. The message is safe to show and asking again straight away will not help."""


class Temporary(Exception):
    """Busy, slow or unreachable: worth one more try."""


class Model:
    def __init__(self, base_url, name, key, database_url, send=None, pause=2):
        self.base_url = base_url.rstrip("/")
        self.name = name
        self.provider = name.partition(":")[2] or None
        self.key = key
        self.database_url = database_url
        self.send = send or self._send
        self.pause = pause  # seconds before trying again

    def ask(self, purpose, system, user, schema, check):
        """Returns the reply as a dict that passes `check`, or raises ModelError. Every attempt is recorded."""
        if not (self.base_url and self.name and self.key):
            raise ModelError("The AI is not set up: LLM_BASE_URL, LLM_MODEL or LLM_API_KEY is empty on the server. "
                             "Ask whoever runs Scout.")

        body = {
            "model": self.name,
            "temperature": 0,
            "max_tokens": MAX_TOKENS,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
        }
        problem = "The AI's answer could not be used."
        for attempt in range(1 if purpose in QUICK else ATTEMPTS):
            if attempt:
                time.sleep(self.pause)
            usage, finish = {}, None
            try:
                reply = self.send(body, QUICK_SECONDS if purpose in QUICK else TIMEOUT_SECONDS)
                usage = reply.get("usage") or {}
                finish = self._finish(reply)
                data = self._read(reply, check)
            except ModelError:
                self._record(purpose, usage, finish, ok=False)
                raise
            except Temporary as error:
                problem, data = str(error), None
            self._record(purpose, usage, finish, ok=data is not None)
            if data is not None:
                return data
            if usage:  # it answered, but not usably: thinking may have used up the room, so the last try goes without
                body = body | {"reasoning": {"enabled": False}}
        raise ModelError(f"{problem} Try again.")

    @staticmethod
    def _finish(reply):
        """Why the model stopped. "length" means it ran out of room."""
        try:
            return reply["choices"][0].get("finish_reason")
        except (KeyError, IndexError, TypeError, AttributeError):
            return None

    def _read(self, reply, check):
        try:
            choice = reply["choices"][0]
            data = json.loads(choice["message"]["content"])
            return data if choice.get("finish_reason") != "length" and check(data) else None
        except (KeyError, IndexError, TypeError, ValueError):
            return None

    def _record(self, purpose, usage, finish, ok):
        # Its own transaction, so a call is counted even when the work around it fails.
        with db.connect(self.database_url) as connection:
            connection.execute(
                "insert into llm_calls (purpose, model, provider, input_tokens, output_tokens, finish_reason, ok)"
                " values (%s, %s, %s, %s, %s, %s, %s)",
                [purpose, self.name, self.provider, usage.get("prompt_tokens"), usage.get("completion_tokens"), finish, ok],
            )

    def _send(self, body, timeout):
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                     "User-Agent": "scout/0.1"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 429 or error.code >= 500:
                raise Temporary(f"The AI service is busy ({error.code}).")
            raise ModelError(f"The AI service refused the request ({error.code}). Check the key and the credits.")
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            raise Temporary("The AI service did not answer.")
