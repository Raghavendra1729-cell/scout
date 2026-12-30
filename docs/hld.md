# Scout: how it is built

![How Scout works, in six steps](architecture.png)

Scout is one agent with fixed steps. **AI** reads and writes, **code** checks and saves, a **person** decides.

## One CV, step by step

1. A CV is uploaded, or sent through the apply link. Code reads its text at once. If there is none, as in a scan, the manager pastes it.
2. The CV is saved as *waiting*, and a worker takes it.
3. Personal details are hidden.
4. The AI judges each rule: met, not met or unclear, and quotes a line.
5. Code looks for that line in the CV. If it is not there, the result is *unclear*.
6. Code saves the results with the rules version and the model, and counts the score.
7. The manager invites the candidate to the chat, and the answers update the results.
8. Code suggests: offer, check first or no.
9. The manager says yes or no, with a reason.
10. Code fills in the letter with what the manager typed. The manager approves and sends it.

## The parts

| Part | What it does |
|---|---|
| Pages, in React | What the manager, the applicant and the candidate see |
| App, in FastAPI | Answers the pages, and does the work of the six steps |
| Worker, inside the app | Checks a few waiting CVs at a time |
| Postgres | All data, the waiting list and the record. Old records cannot be changed |
| Disk | The CV files |
| Caddy | HTTPS. It was already on the server |
| AI model | DeepSeek V4.1 Flash on Together, through Hugging Face. The only part outside the server |

## If the server restarts

Nothing is lost. The waiting list is a status in Postgres, so unfinished checks go back to *waiting*. A check that fails, or
is cut off 3 times, is shown to the manager to try again. This works because there is one app process.

## What leaves the server

1. **To find who it is:** the CV, after code has removed emails, phone numbers and links.
2. **To judge it:** the same CV, now also without name, address, age and gender.
3. **For the rest:** the job text, chat answers, decision reasons and the record for "why?", with known personal details hidden.

So one AI call does read the name, and the one that judges does not. Hiding lowers bias but does not remove it.

## Limits

- No login: anyone with the site types a name. It is saved but not checked, and they can see everything.
- One server and no backups.
