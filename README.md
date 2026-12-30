# Scout

Scout is an AI recruiter that works with a hiring manager from a job description to an offer.

**AI reads and writes, code checks and saves, a person decides.**

![How Scout works, in six steps](docs/architecture.png)

It drafts fair rules for a job, checks every CV against them and marks the line that shows each result, interviews the
candidate by chat, prepares the offer, and can later answer "why?" from the saved record. It never chooses, rejects
or emails anyone. The match score and the suggestion after the chat are worked out by code from the result of each rule.
The AI never gives a score or says who to hire.

**Live:** https://scout-hrise.duckdns.org (an open demo, please use made-up CVs only)

The picture above, to print: [docs/architecture.pdf](docs/architecture.pdf)

**Built with** React, FastAPI, Postgres and Docker. The AI model is DeepSeek V4.1 Flash, through Hugging Face.

## What a good recruiter does, and where Scout does it

| A good recruiter | In Scout |
|---|---|
| Agrees with the manager on what is needed before reading a CV | Asks what is missing, then the manager approves the rules |
| Says no to unfair demands | Refuses "under 30 only" and the like, and says why |
| Reads every CV the same way | Same rules for all. Missing information is "unclear", never a rejection |
| Asks everyone the same questions | Approved main questions, and follow-ups only where something is open |
| Can explain a decision later | Every result has a reason and a line as proof, and "Ask why" answers from the record |
| Leaves the choice to the manager, and tells people kindly | A person says yes or no. An offer or a polite no is drafted for them to send |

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

`compose.yml` and `deploy/` are made for my own server, which already has Caddy and a Docker network called `edge`. On your computer,
use the steps above.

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

## The documents

| Read | For |
|---|---|
| [explain.md](docs/explain.md) | Every step and every file in one line, and why each thing was picked. **Start here** |
| [requirements.md](requirements.md) | What Scout should do, and what it leaves out |
| [hld.md](docs/hld.md) | The parts, and how one CV goes through them |
| [lld.md](docs/lld.md) | The folders, the AI calls and the candidate stages |
| [api.md](docs/api.md), [schema.md](docs/schema.md) | The addresses and the tables |
| [test-results.md](docs/test-results.md) | What was tested, what went wrong and what is still weak |
