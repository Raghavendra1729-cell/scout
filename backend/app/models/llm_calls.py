"""Every call to the AI, with its tokens."""


def add(connection, purpose, model, provider, usage, finish, ok):
    connection.execute(
        """insert into llm_calls (purpose, model, provider, input_tokens, output_tokens, finish_reason, ok)
           values (%s, %s, %s, %s, %s, %s, %s)""",
        [purpose, model, provider, usage.get("prompt_tokens"), usage.get("completion_tokens"), finish, ok])
