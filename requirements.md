# Scout: v0 requirements

Scout is an AI recruiter that works with a hiring manager from role to offer. It recommends and records. **A person decides.**

Constraints: one builder, about 15 working hours, must work for any role. Users: hiring manager, candidate, auditor.

## Functional requirements

### Job and rules
- F1. The manager can upload a job description (PDF, Word), paste it, or describe the role in a few lines.
- F2. Scout asks 2 or 3 questions about what is missing or vague.
- F3. Scout drafts must-have and good-to-have rules. The manager can edit them and must approve them before screening.
- F4. Scout refuses unfair rules (for example "under 30" or "male preferred"), says why, and records the refusal.
- F5. Changing approved rules creates a new version and checks every candidate again. Old rules and results are kept.

### Source
- F6. Scout writes a job advert from the approved rules.
- F7. Each job has an apply link where a candidate can submit a CV.
- F8. The manager can upload many CVs at once (PDF, Word, text).
- F9. If a CV cannot be read (for example a scan), the manager can paste its text. The file is kept, and who pasted and when is recorded.
- F10. Scout drafts a simple outreach message.

### Screen
- F11. Every CV is checked against the same rule version.
- F12. Each rule gets **met**, **not met** or **unclear**. Missing information is unclear, never a rejection.
- F13. "Met" and "not met" show the proof line and its source: **CV** or **chat**.
- F14. Scout confirms each quoted line really is in the source text. If not, the result becomes unclear and is flagged.
- F15. Candidates are grouped: **all must-haves met**, **needs checking** (a must-have unclear, none not met), **a must-have not met**. All groups stay visible. Within a group, order is by good-to-haves met, shown as a count. There is no score.

### Converse
- F16. The manager invites a candidate, who gets a private chat link.
- F17. The candidate is first told it is an AI, what is recorded, and how to ask for a person instead.
- F18. The interview asks about unclear items and the must-haves. The full chat is saved.
- F19. After the chat, results are updated with quotes, and earlier results are kept. A vague answer stays unclear. A chat answer is shown as the candidate's own claim.
- F20. If the CV and chat conflict, Scout shows both and flags it. The manager decides, with a reason.

### Decide and offer
- F21. The manager chooses yes or no and must give a reason.
- F22. On yes, Scout drafts an offer. Salary, start date and terms come from the manager, never made up.
- F23. On no, Scout drafts a polite message. All messages are sent by a person.

### Track and explain
- F24. The home screen shows what is waiting for the manager (rules to approve, CVs to fix, flags, decisions), then the jobs.
- F25. Every step records who (person or Scout), when, what and why. Records are added to, never edited.
- F26. For any candidate, an auditor can see the rule version, proof, chat, decision and reason.
- F27. **Ask why:** a question about a candidate is answered only from the saved record, pointing to the entries used. If the record does not say, Scout says so.

### First visit
- F28. A sample job with made-up CVs is ready, clearly labelled, and can be reset.
- F29. On the sample job only, a "Try as candidate" button opens the chat. It is recorded as a test.

## Non-functional requirements

- **Any role:** nothing is written for one job or industry.
- **Fairness:** name, gender, age, photo and address do not affect results. We test by changing them on the same CV.
- **Explainable:** reasons are saved when the decision is made, not generated later, with the model and provider used.
- **Same input, same result:** the same CV checked against the same rule version returns the saved result. A re-run happens only if a person asks, and is saved next to the old one.
- **Safe input:** text in a CV or chat is information, never an instruction to Scout.
- **Privacy:** CVs and secrets are not committed to git. Candidates cannot see other candidates or the manager's view.
- **Failures are visible:** an unreadable file or failed AI call is shown and can be retried. It never counts against the candidate.
- **Easy to use:** a new tester can run a job end to end without help.

**Targets** (not yet measured; to be tested):

| Item | Target |
|---|---|
| CVs in one upload | up to 30 |
| File size and length | up to 5 MB and 10 pages; larger is refused with a message |
| Time to screen one CV | under 60 seconds |
| Time to screen 30 CVs | under 5 minutes, with progress shown |
| Chat reply | under 10 seconds |

## Not building, and why

| Not building | Why |
|---|---|
| Voice | Optional in the brief. Text is easier to record and check. |
| LinkedIn or web scraping | Terms of service and consent problems. |
| Automatic rejection or hiring | A person decides. |
| AI "fit score" | Hard to explain to an auditor. |
| Sending email, calendar booking | Setup time with little value here. |
| Full logins and roles | Too much for 15 hours. Private links keep views apart, a known limit. |
| Reading scans (OCR) | Quotes would be checked against an AI's reading. The manager pastes the text. |
| HR system integrations, e-signature, negotiation | Not needed to show the journey. |

## If time runs short

1. **Must be solid:** rules and approval, upload, screening with proof, groups, decision, records.
2. **Keep simple:** advert, apply link, outreach, chat interview, offer draft, sample job, ask why.
3. **Drop first:** visual polish, then free-text "ask why" (the candidate record still shows why).

## For submission

Working demo (link or recording up to 5 minutes), code, one-page architecture diagram, AI session history, token usage, AI tools used. Keep the last few hours for testing different roles and preparing these.
