# Scout: low-level design

Plain Python and plain SQL. No ORM, no agent framework, so every file can be explained.

## Folders

```
backend/
  app/
    main.py            starts FastAPI, the worker, and serves the React build
    config.py          reads .env
    db.py              Postgres connection and small query helpers
    schema.sql         tables and add-only triggers
    setup.py           run at deploy as the owner: tables and the restricted app user
    auth.py            typed name in a signed cookie (no password), candidate links, rate limits
    routes/
      manager.py       login, jobs and rules
      candidates.py    upload, results, retry
      public.py        apply, chat and health
    ai/
      client.py        the ONLY file that calls the model
      prompts.py       every prompt and its JSON shape
    extract.py         text from PDF, Word or plain text; size limits
    hide.py            replace personal details with markers, and restore
    quotes.py          is this quote really in the text?
    results.py         each rule's current result (CV, chat, manager) and the candidate's group
    chat.py            the interview: main questions, follow-ups, assessing the answers
    screen.py          one CV: hide, ask, check, save
    worker.py          picks waiting screenings; recovers after a restart
    results.py         current result, conflicts, groups
    stages.py          a candidate's stage and the allowed moves
    rules.py           the draft rules and their approved versions
    intake.py          Scout's questions and first draft of the rules
    fairness.py        refuses unfair rules: patterns in code, then the AI for indirect wording
    interview.py       next question, follow-up limit, update results
    events.py          writes who, what, when and why
  tests/               one test file per module above
frontend/src/
  api.js               all calls to the backend
  pages/               Login, Home, NewJob, Job, Candidate, Apply, Chat
sample/                made-up job and CVs
deploy/scout.caddy     the one site file for the existing Caddy
deploy/deploy.sh       copies the app to the VM and starts it
deploy/make-env.sh     adds missing secrets to the VM's .env
Dockerfile             builds React, then the Python app (ARM)
compose.yml            app and Postgres
```

Files are added when their piece is built, not before.

## One place for AI calls

`ai/client.py` has one function: give it a task name, input and JSON shape, get checked data back. It:

- reads URL, model and key from `.env`; uses temperature 0 and a time limit;
- checks the reply matches the shape, and retries once if it does not;
- writes `llm_calls` (tokens, success) for every attempt;
- is given CV text only after code has removed emails, phone numbers, links and labelled lines;
- raises a clear error, so nothing is half saved.

Tasks in `prompts.py`: questions about the job, draft rules, find personal details, screen, next interview turn, judge chat answers, draft text, ask why. Tests use a fake client and spend no credits.

**Screening prompt, changed from the test:** pick the single line that proves the rule **most directly** (a dated job title over a profile summary).

**Quote check:** remove all spaces and line breaks from both the quote and the text, then look for the quote. Then find the same place in the original to show it. Very short quotes are refused. A word split with a hyphen across lines is not handled.

## Candidate stages

The stage is worked out by `stages.py` from the saved rows. It is not a column anyone can edit.

| Stage | Next | Moved by |
|---|---|---|
| received | checking | Scout |
| checking | screened, needs text, or check failed | Scout |
| needs text | checking | Manager pastes text |
| check failed | checking | Manager retries |
| screened | invited | Manager |
| invited | interviewing | Candidate accepts the notice |
| interviewing | interviewed, or wants a person | Candidate; Scout ends it at the limit |
| screened, interviewed, wants a person | decided yes or no | **Manager only**, with a reason |
| decided | draft ready | Scout drafts, on the manager's request |
| draft ready | sent | Manager |

- Applicants and uploads both start at *received*.
- Scout can never move anyone to *decided* or *sent*.
- A manager may change a decision; it is a new row with a new reason.
- If rules change, undecided candidates are checked again. Decided ones are checked too, keep their decision and are flagged.

## Build order

Each piece ends with its tests passing and the app deployed.

| # | Piece | Done when |
|---|---|---|
| 1 | **Empty app live on the VM** | HTTPS page and `/health` show app and database up; other apps unaffected |
| 2 | Database and record | Tables made; tests show edit and delete are refused |
| 3 | Name entry, job, rules typed by hand and approved | A version is saved with who and when |
| 4 | **One real PDF CV, upload to result with proof** | On the live site: each rule, quote and reason |
| 5 | Scout asks questions and drafts rules; unfair rules refused | A pasted or uploaded job gives approvable rules |
| 6 | Many CVs: worker, groups, paste text, retry | A restart halfway loses nothing |
| 7 | Candidate record, decision with reason | The auditor view is complete |
| 8 | Chat interview and result updates | Test chat changes an unclear rule, old result kept |
| 9 | Offer and message drafts | Terms come only from the manager |
| 10 | Apply link, advert, outreach | A stranger can apply |
| 11 | Home list, sample job, try as candidate | A new tester needs no help |
| 12 | Ask why | Cites the record or says "not recorded" |
| 13 | Fairness test, other roles, recording, diagram | Ready to submit |

If time runs short, cut 12, then the outreach in 10. Keep 13.

For piece 4, use your own CV or a made-up PDF: it goes to an outside model provider, so not someone else's without consent.
