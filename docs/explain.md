# Scout, explained

Scout helps a hiring manager go from a job description to an offer. One rule shapes all of it:
**AI reads and writes, code checks and saves, a person decides.**

## One CV, from upload to offer

| Step | What happens | Who | Where |
|---|---|---|---|
| 0 | The manager adds a job. Scout asks up to 3 questions and drafts rules. Every line that became no rule is shown with why, and the manager can add it back. The manager edits and approves the rules as version 1 | AI drafts, person approves | `intake.py`, `fairness.py`, `approval.py` |
| 1 | A CV is uploaded, or sent through the apply link | person | `controllers/candidates.py`, `controllers/advert.py` |
| 2 | Text is read from the PDF, Word or text file, in a separate process. A scan is kept and waits for pasted text | code | `extract.py` |
| 3 | A row is saved with status **waiting** | code | `cvs.py`, `models/screenings.py` |
| 4 | The background worker takes it | code | `worker.py` |
| 5 | Code takes out emails, phones and links. Then **one AI call reads the CV, name included, only to find** the name, address, age and gender. Code swaps them all for markers like `[NAME_1]`. The AI call that judges gets only that text | code, AI finds, code removes | `hide.py`, `screen.py` |
| 6 | The AI judges each rule: met, not met or unclear, with a reason and a quote | AI | `screen.py`, `ai/prompts.py` |
| 7 | Code looks for the quote in the CV. Not there means **unclear**, with a flag | code | `quotes.py`, `screen.py` |
| 8 | Results are saved with the rules version and model. The candidate is put in one of three groups, and the match score is counted | code | `scoring.py` |
| 9 | The manager invites them. If a must-have already failed, the next step is the decision and the chat is a choice. Same main questions for everyone, at most 2 follow-ups per question and 8 in a chat | person, then AI | `chat.py`, `follow_ups.py` |
| 10 | Chat answers become results, with the candidate's own words. Something said under one question counts for every rule. Met against not met is a conflict for the manager. By fixed steps, code suggests: go ahead to an offer, check first, or do not go ahead | AI, checked by code | `answers.py`, `scoring.py` |
| 11 | The manager settles what differs, then says yes or no, with a reason. An unfair-looking reason is pointed out. The score and the suggestion are saved with the decision, as they were shown | **person** | `controllers/decisions.py` |
| 12 | Scout fills an offer template with what the manager typed. The manager edits, approves and sends it | code, then person | `letters.py` |

Files without a folder are in `services/`.

At any time, **Ask why** answers a question using only the saved record (`why.py`).

Two things that are easy to ask about:

- **Place.** The address is hidden from the AI. So if a rule is about where someone lives, code replaces "the CV does not say"
  with "the address is hidden on purpose", and it is asked in the chat.
- **The candidate's own questions**, such as the salary, are shown on top of their page. Scout never answers them.

## Each file in one line

### Backend, `backend/app/`

It is MVC, with one extra layer for the work itself:

| Part | Folder | Its one job |
|---|---|---|
| **M**odel | `models/` | The database. Every SQL query is here and nowhere else |
| **V**iew | `frontend/` | The pages a person sees |
| **C**ontroller | `controllers/` | Takes a web request, checks it, calls the others, answers |
| Services | `services/` | What a recruiter does: read a CV, hide, check, chat, score. The AI calls are here too |

Controllers use services and models. Services use models. Never the other way round. `test_structure.py` fails if someone
breaks this. One example, uploading a CV: `controllers/candidates.py` takes the file, `services/cvs.py` reads it and keeps it,
`models/candidates.py` saves the row.

| File | What it does |
|---|---|
| `main.py` | Starts the app, the worker, and serves the web pages |
| `config.py` | Reads settings from the environment |
| `setup.py` | Run at each deploy: makes the tables and the limited database user. The only SQL outside `models/` |

**Models**, about one per table:

| File | What it does |
|---|---|
| `models/schema.sql` | The tables, and the triggers that stop the record being changed |
| `models/db.py` | Opens a Postgres connection |
| `models/jobs.py`, `rules.py` | Jobs, and their draft and approved rules |
| `models/candidates.py`, `screenings.py` | People, and the checks of their CV. A check that is "waiting" is the queue |
| `models/results.py` | What was found for each rule, from the CV, the chat or the manager |
| `models/interviews.py` | The chats and their messages |
| `models/decisions.py`, `drafts.py` | Yes or no, and the advert and letters |
| `models/events.py`, `llm_calls.py` | Who did what, when and why, and every AI call with its tokens |

**Services**:

| File | What it does |
|---|---|
| `services/intake.py` | Scout's questions and first draft of the rules. Code checks that no line of the job description went missing |
| `services/fairness.py` | Refuses unfair rules and warns about unfair reasons |
| `services/approval.py` | When rules may be approved, and the next version |
| `services/advert.py` | Writes the advert from the approved rules and the facts in the job description. Code drops refused lines first, and refuses a number that is not in the source |
| `services/extract.py` | Gets text out of a CV file, within size limits |
| `services/cvs.py` | Adds a CV: reads it, keeps the file, puts it in the queue |
| `services/hide.py` | Swaps personal details for markers, and back |
| `services/screen.py` | Checks one CV: hide, ask the AI, check, save |
| `services/quotes.py` | Is this quote really in the text? |
| `services/worker.py` | Takes waiting CVs one by one, and recovers after a restart |
| `services/scoring.py` | What each rule currently says, and what follows from it: the group, the match score and the suggestion after the chat |
| `services/chat.py` | The interview: start, answer, what comes next, ask for a person |
| `services/follow_ups.py` | Whether to ask more, and that the question is fair and does not give the answer away |
| `services/answers.py` | After the chat: the answers become results, with proof in their own words |
| `services/mask.py` | Hides a known person's details in text written after the CV |
| `services/overview.py` | Puts together what the manager sees: a person's page, and the list of a job |
| `services/waiting.py` | The next step for each person |
| `services/letters.py` | The offer and rejection templates |
| `services/why.py` | Ask why, answered from the record only. Code adds what is easy to miss: rules never asked, and whether a chat happened |
| `services/sample.py` | The made-up sample job and its five CVs. `scanned-cv.pdf` is the scan |
| `services/ai/client.py` | The only file that calls the AI |
| `services/ai/prompts.py` | Every prompt and the JSON shape expected back |

**Controllers**:

| File | What it does |
|---|---|
| `controllers/shared.py` | What all of them need: who is asking, clean text, a job or person that must exist |
| `controllers/auth.py` | Keeps the typed name in a signed cookie |
| `controllers/home.py` | Typing a name, and the home page |
| `controllers/jobs.py` | Add a job, agree on its rules |
| `controllers/candidates.py` | Upload, results, invite |
| `controllers/decisions.py` | Settle a difference, decide yes or no, ask why |
| `controllers/chat.py` | The candidate's chat, opened by a private link |
| `controllers/advert.py` | Advert, apply link, closing a job |
| `controllers/letters.py` | Draft, edit, approve and mark a letter as sent |
| `controllers/sample.py` | Open or reset the sample job |
| `controllers/health.py` | Health check |

### Web pages, `frontend/src/`

| File | What it does |
|---|---|
| `main.jsx` | Starts React |
| `App.jsx` | Picks the page from the address |
| `api.js` | Every call to the backend |
| `ui.jsx` | The small pieces all pages share: a button that shows it is working, errors, copy, file drop, advert text, result strokes |
| `useMedia.js` | Is this a phone? |
| `DemoNotice.jsx` | The "public demo" words |
| `shell/Sidebar.jsx`, `shell/Tabs.jsx` | The blue sidebar (a top bar on a phone), and tabs that work with the arrow keys |
| `pages/Login.jsx`, `pages/Example.jsx` | The first page, and the small marked CV on it |
| `pages/Home.jsx`, `pages/home.js` | One row per job, and the counting behind its numbers |
| `pages/NewJob.jsx` | Add a job |
| `pages/Job.jsx` | One job: loads it and shows three tabs |
| `pages/job/Candidates.jsx`, `AddCvs.jsx` | The list with its filter, and the drop area |
| `pages/job/Rules.jsx`, `Intake.jsx` | The rules tab, and Scout's questions before it |
| `pages/job/RuleEditor.jsx`, `RuleRow.jsx` | Change, save and approve rules, one line each |
| `pages/job/LeftOut.jsx` | Lines refused or left out, and why |
| `pages/job/Advert.jsx` | The advert, its apply link and the message to send |
| `pages/Candidate.jsx` | One person: loads them and puts the parts below together |
| `pages/candidate/steps.js`, `Top.jsx` | What the result line, the next step and "look at this before you decide" say, and the top of the page |
| `pages/candidate/Score.jsx` | The suggestion, the match score, and what to look at before deciding |
| `pages/candidate/marks.js`, `Marked.jsx`, `Cv.jsx` | Finds the proof lines in the CV, draws the highlighter, shows the paper |
| `pages/candidate/Rules.jsx`, `Settle.jsx` | The rules with result, reason and proof, and settling a CV against a chat |
| `pages/candidate/Conversation.jsx`, `Letter.jsx`, `History.jsx` | The other tabs |
| `pages/candidate/DecisionBar.jsx`, `AskWhy.jsx`, `Unread.jsx` | Yes or no with a reason, the ask why panel, a CV that could not be read |
| `pages/Apply.jsx` | The public advert and apply form |
| `pages/Chat.jsx`, `pages/chat/` | The interview: notice, messages, answer box, ask for a person |
| `styles/` | Plain CSS: `fonts`, `base` (colours, buttons), `shell`, then one file per group of pages |
| `fonts/` | The two fonts, kept here so nothing loads from Google |

The pages have one idea: a recruiter reads a CV with a pen and three highlighters. Blue is the pen. Green, yellow and pink
are only ever met, unclear and not met, always with the word.

### The rest

| File | What it does |
|---|---|
| `Dockerfile` | Builds the web pages, then the Python app |
| `compose.yml` | Runs the app and Postgres |
| `deploy/deploy.sh` | Copies the app to the server and starts it |
| `deploy/make-env.sh` | Adds missing secrets on the server, never prints them |
| `deploy/scout.caddy` | HTTPS for the site, on the server's existing Caddy |
| `backend/tests/` | The automated tests, with a stand-in AI. `test_security.py` is what the security reviews found, `test_break.py` what trying to break it found |
| `scripts/` | Runs with the real model, with expected answers written first. [scripts/README.md](../scripts/README.md) says what each one is. `serve.sh` starts Scout on your own computer |

## Why each thing

| Picked | Instead of | Why |
|---|---|---|
| Fixed steps | An agent that decides what to do next | Every step can be named, tested and audited |
| AI gives a quote, code checks it | Trusting the AI's answer | An invented line cannot become proof |
| Met / not met / unclear | Yes or no | Missing information must not reject anyone |
| A match score counted by code | A score from the AI | Must-haves count 2 points, good-to-haves 1, only when met. Anyone can check it with a pencil, and it is saved with each decision. The groups still come first, so a high score never hides a must-have that is not met |
| A suggestion by three fixed steps | Asking the AI "should we hire?" | A must-have not met: do not go ahead. Something open, the CV and the chat differ, the rules changed since, a reason to do with religion, health or family, or a try to instruct the AI: check first. Otherwise: go ahead to an offer. The same results always give the same suggestion, and a person can decide against it |
| A person decides | Auto reject or hire | It is their call, and they are accountable for it |
| Hiding personal details from the call that judges | Sending the CV as it is | Less chance for name, age or gender to sway a result. Code alone cannot find a name, so a separate call does |
| FastAPI (Python) | A larger framework | Small, clear, and good at checking what comes in |
| Plain SQL with psycopg | An ORM | Every query can be read and explained |
| Postgres | SQLite or a document store | Real locks, and it can refuse edits to the record itself |
| A "waiting" status as the queue | Redis or Celery | One less service. A restart loses nothing |
| Add-only tables with triggers | Trusting the app code | History cannot be rewritten, even by a bug |
| React and Vite, plain CSS | A component library | Few parts, all of them ours to explain |
| Checking for news every 2 seconds | WebSockets | Much simpler, and fine for a few users |
| pdfplumber, python-docx | An OCR service | Reads the real text. Guessed text cannot be quoted as proof |
| Reading files in a separate process | Reading them inside the app | A harmful file cannot take the app down |
| DeepSeek V4.1 Flash on Together, via Hugging Face | A larger model | Cheap: a full run of 320 calls cost $0.038. Changing model is one setting |
| Templates for letters | AI written letters | A salary or date can only be what the manager typed |
| Docker on the existing VM | A new server or a cloud service | Free, always on, and other apps there are untouched |
| A typed name, no password | Real accounts | A reviewer can try it at once. **A real version needs accounts** |

## Limits to say out loud

- There is no login and no rate limit.
- Code can check a quote exists, not that it proves the rule. The manager judges that.
- Hiding details lowers bias but does not remove it.
- One server, one app process, no backups.
