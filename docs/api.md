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
| `POST /login`, `POST /logout` | Start or end a session |
| `GET /me` | Who is logged in |
| `GET /home` | What is waiting, then jobs |
| `POST /jobs` | New job from pasted text. Later: a file too, and Scout's 2 or 3 questions |
| `GET /jobs/{id}` | Job, rules, links, progress |
| `POST /jobs/{id}/answers` | Draft rules and main questions, with any refused rules and why |
| `PUT /jobs/{id}/rules` | Save edits to the draft rules |
| `POST /jobs/{id}/approve` | New rule version from the rules sent, if nobody approved one meanwhile. Later: queues every candidate |
| `POST /jobs/{id}/drafts` | Draft an advert or outreach message |
| `POST /jobs/{id}/cvs` | Upload up to 30 files; returns at once |
| `GET /jobs/{id}/candidates` | Three groups, stage and progress (the page polls this) |
| `GET /candidates/{id}` | Full record: rules, proof, reasons, chat, decisions, events |
| `PUT /candidates/{id}/text` | Paste text for an unreadable CV |
| `POST /candidates/{id}/check` | Retry a failure, or re-run on request |
| `POST /candidates/{id}/resolve` | Settle a conflict, with a reason |
| `POST /candidates/{id}/invite` | Create the chat link |
| `POST /candidates/{id}/decision` | Yes or no; a reason is required |
| `POST /candidates/{id}/drafts` | Draft an offer (with the manager's terms) or a message |
| `POST /candidates/{id}/ask` | Ask why; answer cites record entries or says "not recorded" |
| `POST /drafts/{id}/sent` | A person marks it as sent |
| `POST /sample/reset` | Archive the sample job and make a fresh one |
| `POST /sample/candidates/{id}/try` | Test chat, sample job only |

## Applicant and candidate

| Endpoint | Does |
|---|---|
| `GET /apply/{token}` | The advert and a notice on how the CV is used |
| `POST /apply/{token}` | Name, contact and CV |
| `GET /chat/{token}` | Notice, or the conversation so far |
| `POST /chat/{token}/consent` | Accept and start |
| `POST /chat/{token}/messages` | Send an answer, get the next question |
| `POST /chat/{token}/human` | Ask for a person instead |

`GET /health` reports that the app and database are up.

## Rules for every endpoint

- A candidate or applicant never receives rules, results, reasons or other people.
- Files over 5 MB or 10 pages, or of the wrong type, are refused with a plain message.
- **Protect the credits:** apply, chat and ask are rate limited; each job has a cap on applications, and each chat a cap on messages and length.
- A failed AI call returns a clear error and can be retried. Nothing is half saved.
