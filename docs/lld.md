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
- checks the reply matches the shape, and tries once more if it does not, never a third time;
- writes `llm_calls` (tokens, success, why it ended) for every attempt;
- is given CV text only after code has removed emails, phone numbers, links and labelled lines;
- raises a clear error, so nothing is half saved.

Tasks in `prompts.py`: questions about the job, draft rules, check fairness (of rules, adverts and follow-ups), check a decision reason, find personal details, screen, next interview turn, judge chat answers, write the advert, ask why. Tests use a fake client and spend no credits.

**Screening prompt, changed from the test:** pick the single line that proves the rule **most directly** (a dated job title over a profile summary).

**Interview questions** are open, and code replaces a follow-up that gives the answer away. Only things like shifts, place or start date are asked as yes or no.

**Quote check:** remove all spaces and line breaks from both the quote and the text, then look for the quote. Then find the same place in the original to show it. Very short quotes are refused. A word split with a hyphen across lines is not handled.

## Candidate stages

The stage is worked out from the saved rows (`waiting.py` gives the next step). It is not a column anyone can edit.

| Stage | Next | Moved by |
|---|---|---|
| received | checking | Scout |
| checking | screened, needs text, or check failed | Scout |
| needs text | checking | Manager pastes text |
| check failed | checking | Manager retries |
| screened | invited | Manager |
| invited | interviewing | Candidate accepts the notice |
| interviewing | interviewed, or wants a person | Candidate; Scout ends it at the limit |
| screened, invited, interviewed, wants a person | decided yes or no | **Manager only**, with a reason |
| decided | draft ready | Scout drafts, on the manager's request |
| draft ready | sent | Manager |

- Applicants and uploads both start at *received*.
- Scout can never move anyone to *decided* or *sent*.
- A manager may change a decision; it is a new row with a new reason.
- If rules change, undecided candidates are checked again. Decided ones are checked too, keep their decision and are flagged.

## Build order, as planned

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
