# Scout: API

JSON under `/api`. Files are sent as form uploads. Every change writes an `events` row.

## Access

| Who | How |
|---|---|
| Manager | `POST /login` with a name only, then a signed cookie. **No password, and the name is not verified.** |
| Applicant | The job's apply token in the address |
| Candidate | Their private invite token in the address; sees only their own chat |

## Manager

| Endpoint | Does |
|---|---|
| `POST /sample`, `POST /sample/reset` | Open the sample job, or put it aside and make a fresh one |
| `GET /sample/scan` | The sample's scanned CV, a picture of a made-up page |
| `POST /login`, `POST /logout` | Start or end a session |
| `GET /me` | Who is logged in |
| `GET /home` | What is waiting for the manager (one line per person with their next step), then jobs with how many CVs each has and how many are done |
| `POST /jobs` | New job from a title and text |
| `GET /jobs/{id}` | Job, draft and approved rules, advert with its apply link, open or closed |
| `POST /job-file` | Text of a PDF or Word job description, to check before saving |
| `POST /jobs/{id}/questions` | Up to 3 questions about what is missing (asked once, then kept) |
| `POST /jobs/{id}/draft` | From the answers: draft rules and main questions, with every line that was refused or left out, and why |
| `PUT /jobs/{id}/rules` | Save edits to the draft rules; unfair wording is refused and recorded |
| `POST /jobs/{id}/approve` | Saves the rules as a new version, unless someone else approved one meanwhile. Every candidate already in the job is then checked again |
| `POST /jobs/{id}/advert`, `/advert/approve` | Draft the advert and outreach from the approved rules and the facts in the job description; approve after a fairness check |
| `POST /jobs/{id}/close` | Stop or restart applications |
| `POST /jobs/{id}/cvs` | Upload up to 30 files. Answers when the files are read; the AI checks run afterwards |
| `GET /jobs/{id}/candidates` | Three groups, each person's match score, suggestion and next step, progress (the page asks again while CVs are being checked) |
| `GET /candidates/{id}` | Full record: group, match score, suggestion after the chat, next step, rules, proof, reasons, chat, the candidate's own questions, decisions, events, and the CV as read with contact details, address, age and gender left out |
| `PUT /candidates/{id}/text` | Paste text for an unreadable CV |
| `POST /candidates/{id}/check` | Retry a check that failed |
| `POST /candidates/{id}/resolve` | Settle where the CV and the chat disagree or give different details, with a reason |
| `POST /candidates/{id}/assess` | Assess a finished chat again if the AI failed |
| `POST /candidates/{id}/invite` | Create the chat link |
| `POST /candidates/{id}/decision` | Yes or no; a reason is required |
| `POST /candidates/{id}/letter` | Draft an offer (with the company, salary, start date and terms the manager types; a blank shows as a line) or a rejection, after a decision |
| `PUT /letters/{id}`, `POST /letters/{id}/approve`, `/sent` | Edit, approve, mark as sent. Scout sends nothing |
| `POST /candidates/{id}/ask` | Ask why; answer cites record entries or says "not recorded" |

## Applicant and candidate

| Endpoint | Does |
|---|---|
| `GET /apply/{token}` | The job title, the advert and whether the job is open |
| `POST /apply/{token}` | Name, contact and CV. Says only whether the file could be read |
| `GET /chat/{token}` | The job title and how many questions, or the conversation so far and which question it is on |
| `POST /chat/{token}/start` | Accept and start |
| `POST /chat/{token}/answer` | Send an answer, get the next question |
| `POST /chat/{token}/person` | Ask for a person instead |

The notices on how the CV and the answers are used are part of the pages.

`GET /api/health` reports that the app and database are up.

## Rules for every endpoint

- A candidate or applicant never receives rules, results, reasons or other people.
- Files over 5 MB, PDFs over 10 pages, text over 40,000 characters and other types of file are refused with a plain message.
- **No rate limits.** The site is open, so anyone can upload, apply or ask and spend AI credits. An answer is at most 2,000 characters and a chat has at most two follow-ups per question and eight in all.
- If an AI call fails, the page says so and it can be tried again. Two calls do not stop the person: the chat moves to the next question, and a decision is saved with a note that its reason was not checked.
