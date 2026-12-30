# Scout

Scout is an AI recruiter that works with a hiring manager from a job description to an offer.

**AI reads and writes, code checks and saves, a person decides.**

It drafts fair rules for a job, checks every CV against them and marks the line that shows each result, interviews the
candidate by chat, prepares the offer, and can later answer "why?" from the saved record. It never chooses, rejects
or emails anyone. The match score and the suggestion after the chat are worked out by code from the result of each rule.
The AI never gives a score or says who to hire.

**Live:** https://scout-hrise.duckdns.org (an open demo, please use made-up CVs only)

One page on how it works: [docs/architecture.pdf](docs/architecture.pdf)

## What to click first

1. Type any name, then **Try the sample job**. It has five made-up CVs.
2. Open **Asha Verma**. Click a rule: the highlighter draws over its line in the CV.
3. Press **Invite to chat**, then **Try the chat as this candidate**. Ask a question back, or give a vague answer.
4. Come back and reload. Look at the suggestion and what to check, say **Yes** or **No** with a reason, and draft the letter.
5. Open **Ask why** and ask what was not checked.

Then add a job of your own. Put an unfair line in it, such as "under 30 only", and see what happens to it.

## Run it

You need Python 3.12 or newer, Node 24, `psql`, and Docker for a throwaway Postgres.

```sh
docker run -d --name scout-pg -p 54329:5432 -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16-alpine
cp .env.example .env                      # then fill in LLM_API_KEY (a Hugging Face token)
(cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt)
(cd frontend && npm ci && npm run build)
sh scripts/serve.sh 54329 scout_local 8080 /tmp/scout-files /tmp/scout.log
```

Open http://localhost:8080 in Chrome or Firefox. `serve.sh` starts with an **empty database each time**.
To stop it: `kill $(cat /tmp/scout.log.pid)`.

On a server it runs with Docker Compose: see `compose.yml` and `deploy/`.

## Test it

```sh
(cd backend && .venv/bin/python -m pytest -q)   # needs the Postgres above. The AI is a stand-in: no key, no cost
(cd frontend && npm test)
```

`scripts/` holds the runs with the real model, each with the expected answers written first. They cost a few cents.
Results, including what went wrong: [docs/test-results.md](docs/test-results.md)

## Limits

- **No login and no rate limits.** Anyone with the link sees every CV and can spend the AI credits. Names are typed, not verified.
- Code checks that a quoted line is really in the CV, not that it proves the rule. The manager judges that.
- Hiding name, address, age and gender lowers bias but does not remove it. One AI call does read the name, only to find it.
- Scanned CVs are not read. The manager pastes the text.
- One server, one app process, no backups. Scout sends no email.

## AI tools and token usage

- **Inside Scout:** DeepSeek V4.1 Flash on Together, through Hugging Face. Scout saves the tokens of every call in `llm_calls`.
- **To build it:** Claude Code. The AI wrote the code and these documents. I planned the steps with it, tried the site myself
  and said what to change.

Counted from the Claude Code session logs on 30 December 2026. "Cache" is the same conversation being read again on each step.

| Session | Model | Input | Output | Cache written | Cache read |
|---|---|---|---|---|---|
| Building Scout | Claude Sonnet 5.6 | 868 | 722,500 | 1.66 million | 66.7 million |
| Building Scout | Claude Opus 5.6 | 204 | 269,661 | 1.39 million | 21.3 million |
| Planning, testing and the last fixes | Claude Opus 5.6 | 1,218 | 514,507 | 2.52 million | 96.2 million |

## More

[explain.md](docs/explain.md) every step and file in one line, and why each thing was picked.
[requirements.md](requirements.md), [hld.md](docs/hld.md), [lld.md](docs/lld.md), [api.md](docs/api.md), [schema.md](docs/schema.md)
