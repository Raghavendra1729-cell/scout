"""The one place that calls the model. The network is replaced by `send`."""

import json

import pytest

from app.models import db
from app.services.ai.client import Model, ModelError, Temporary

SCHEMA = {"type": "object"}


def reply(content, finish="stop"):
    return {"choices": [{"message": {"content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20}}


def make(database, *replies):
    sent, waits = [], []

    def send(body, timeout):
        sent.append(body)
        waits.append(timeout)
        answer = replies[len(sent) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    model = Model("https://example.invalid/v1", "org/model:together", "secret-key", database["app"],
                  send=send, pause=0)
    model.waits = waits
    return model, sent


def ask(model):
    return model.ask("screen", "system text", "user text", SCHEMA, lambda data: "ok" in data)


def calls(database):
    with db.connect(database["app"]) as connection:
        return connection.execute(
            "select purpose, model, provider, input_tokens, output_tokens, ok from llm_calls order by id").fetchall()


def test_asks_for_json_and_records_the_tokens(database):
    model, sent = make(database, reply(json.dumps({"ok": 1})))

    assert ask(model) == {"ok": 1}

    [body] = sent
    assert (body["model"], body["temperature"]) == ("org/model:together", 0)
    assert body["response_format"]["json_schema"]["schema"] == SCHEMA
    assert calls(database) == [{"purpose": "screen", "model": "org/model:together", "provider": "together",
                                "input_tokens": 100, "output_tokens": 20, "ok": True}]


@pytest.mark.parametrize("bad", [
    reply("not json"), reply('{"wrong": 1}'), reply('{"ok": 1}', finish="length"), Temporary("busy"),
])
def test_a_bad_answer_is_tried_once_more(database, bad):
    model, sent = make(database, bad, reply('{"ok": 2}'))

    assert ask(model) == {"ok": 2}
    assert [row["ok"] for row in calls(database)] == [False, True]


def test_a_try_lost_to_thinking_is_followed_by_one_without_it(database):
    """The model can spend its whole allowance on hidden thinking and send back nothing."""
    model, sent = make(database, reply("", finish="length"), reply('{"ok": 2}'))

    assert ask(model) == {"ok": 2}
    first, second = sent
    assert first["max_tokens"] == second["max_tokens"] == 16000
    assert "reasoning" not in first and second["reasoning"] == {"enabled": False}
    with db.connect(database["app"]) as connection:  # so that a cut off answer can be told from a wrong one later
        assert [row["finish_reason"] for row in connection.execute("select finish_reason from llm_calls order by id")] == ["length", "stop"]


def test_a_busy_service_is_asked_the_same_thing_again(database):
    model, sent = make(database, Temporary("busy"), reply('{"ok": 2}'))

    assert ask(model) == {"ok": 2}
    assert sent[0] == sent[1]


def test_it_gives_up_after_two_tries(database):
    model, sent = make(database, reply("no"), reply("still no"), reply('{"ok": 1}'))

    with pytest.raises(ModelError):
        ask(model)
    assert len(sent) == 2


def test_a_refusal_is_not_retried_and_does_not_leak_the_key(database):
    model, sent = make(database, ModelError("The AI service refused the request (401)."))

    with pytest.raises(ModelError) as problem:
        ask(model)
    assert len(sent) == 1 and "secret-key" not in str(problem.value)


def test_without_a_key_nothing_is_sent(database):
    model = Model("https://example.invalid/v1", "org/model", "", database["app"])

    with pytest.raises(ModelError, match="LLM_API_KEY"):
        ask(model)


def test_a_candidate_waits_for_one_short_try_only(database):
    model, sent = make(database, Temporary("slow"), reply('{"ok": 1}'))

    with pytest.raises(ModelError):
        model.ask("follow up", "system text", "user text", SCHEMA, lambda data: "ok" in data)
    assert len(sent) == 1 and model.waits == [30]
