# Scout: low-level design

Plain Python and plain SQL. No ORM, no agent framework, so every file can be explained.

## Folders

MVC, plus services for the work itself:

- `backend/app/models/` is the only place with SQL, about one file per table.
- `frontend/src/` is the view.
- `backend/app/controllers/` takes web requests and answers them.
- `backend/app/services/` holds the recruiter's steps and the AI calls.

Controllers use services and models, services use models, never the other way round. A test checks this.
`backend/tests/` has the tests and `deploy/` the server files.
[explain.md](explain.md) says what each file does, in one line.

## One place for AI calls

`services/ai/client.py` has one function: give it a task name, input and JSON shape, get checked data back. It:

- reads URL, model and key from `.env`; uses temperature 0 and a time limit;
- checks the reply matches the shape. If it does not, or the service is busy, it tries once more, never a third time. The follow-up question in the chat gets one short try, because the candidate is waiting;
- writes `llm_calls` (tokens, success, why it ended) for every attempt;
- is given CV text only after code has removed emails, phone numbers, links and labelled lines;
- raises a clear error, so nothing is half saved.

Tasks in `prompts.py`: questions about the job, draft rules, check fairness (of rules, adverts and follow-ups), check a decision reason, find personal details, screen, next interview turn, judge chat answers, write the advert, ask why. Tests use a fake client and spend no credits.

**Screening prompt:** pick the single line that proves the rule **most directly** (a dated job title over a profile summary).

**Interview questions** are open, and code replaces a follow-up that gives the answer away. Only things like shifts, place or start date are asked as yes or no.

**Quote check:** remove all spaces and line breaks from both the quote and the text, and write quote marks and dashes the same way. Then look for the quote, and show that place as the CV has it. A short word such as "Python" counts only if it is an item of its own in a list. A word split with a hyphen across lines is not handled.

## Candidate stages

The stage is worked out from the saved rows (`waiting.py` gives the next step). It is not a column anyone can edit.

| Stage | Next | Moved by |
|---|---|---|
| received | checking, or needs text | Scout |
| checking | screened, or check failed | Scout |
| needs text | checking | Manager pastes text |
| check failed | checking | Manager retries |
| screened | invited | Manager |
| invited | interviewing | Candidate accepts the notice |
| interviewing | interviewed, or wants a person | Candidate, by answering the last question or asking for a person |
| any stage | decided yes or no | **Manager only**, with a reason |
| decided | draft ready | Scout drafts, on the manager's request |
| draft ready | sent | Manager |

- Applicants and uploads both start at *received*.
- Scout can never move anyone to *decided* or *sent*.
- A manager may change a decision; it is a new row with a new reason.
- If rules change, undecided candidates are checked again. Decided ones are checked too, keep their decision and are flagged.
