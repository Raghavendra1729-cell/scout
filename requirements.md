# Scout: v0 requirements

Scout is an AI recruiter that works with a hiring manager from role to offer. It recommends and records. **A person decides.**

One builder, about 15 hours. Users: hiring manager, candidate, auditor.

## Functional requirements

### Job and rules
- F1. The manager can upload a job description (PDF, Word), paste it, or describe the role in a few lines.
- F2. Scout asks 2 or 3 questions about what is missing or vague.
- F3. Scout drafts must-have and good-to-have rules. Scout also drafts the main interview questions. The manager can edit both and must approve them before screening.
- F4. Scout refuses unfair rules (for example "under 30" or "male preferred"), says why, and records the refusal.
- F5. Changing approved rules creates a new version and checks every candidate again. Old rules and results are kept. Earlier chats stay tied to their version; only new questions are asked.

### Source
- F6. Scout writes a job advert from the approved rules and the facts in the job description. Refused lines never come back in it.
- F7. Each job has an apply link where a candidate can submit a CV.
- F8. The manager can upload many CVs at once (PDF, Word, text).
- F9. If a CV cannot be read (for example a scan), the manager can paste its text. The file is kept, and who pasted and when is recorded.
- F10. Scout drafts a simple outreach message.

### Screen
- F11. Every CV is checked against the same rule version.
- F11a. A rule a CV would hardly ever show (shifts, availability) can be marked **ask in interview**. It is not checked in the CV. In the score it counts as open until it is asked, and in the groups once it is answered. Scout suggests it; the manager decides.
- F11b. When rules change, a rule with unchanged wording keeps its saved result. Only new or reworded rules are checked again.
- F12. Each rule gets **met**, **not met** or **unclear**. Missing information is unclear, never a rejection.
- F13. "Met" and "not met" show the proof line and its source: **CV** or **chat**. Every result saves one short reason.
- F14. Personal details are replaced with markers before screening. Scout confirms each quoted line is in that hidden text, and in the original once the markers are restored. If not, the result becomes unclear and is flagged. The record keeps both.
- F15. Candidates are grouped: **all must-haves met**, **needs checking** (a must-have unclear, none not met), **a must-have not met**. All groups stay visible. Within a group, the highest match score comes first.
- F15a. Each candidate has a **match score** out of 100, counted by code from the rules: a must-have met is 2 points, a good-to-have met is 1, anything else is 0. It shows the score from the CV alone, the score after the chat, what is still open, and what to look at before deciding. It is saved with the decision. It never decides.
- F15b. After the chat Scout **suggests** one of three, by fixed steps: *do not go ahead* if a must-have is not met, *check first* if one is still open, the CV and the chat differ, either holds instructions aimed at an AI, the rules changed after the chat, or a must-have is not met for a reason to do with religion, health or family, otherwise *go ahead to an offer*. It gives the reason, and the record keeps what was suggested next to what the person decided.

### Converse
- F16. The manager invites a candidate, who gets a private chat link.
- F17. The candidate is first told it is an AI, what is recorded, and how to ask for a person instead.
- F18. Everyone for a job gets the same approved main questions, in the same words. Follow-ups are only for unclear items or conflicts, at most two per item, each with its reason saved. The full chat is saved.
- F19. After the chat, results are updated with quotes, and earlier results are kept. A vague answer stays unclear. A chat answer is shown as the candidate's own claim.
- F20. If the CV and chat conflict, Scout shows both and flags it. The manager decides, with a reason.

### Decide and offer
- F21. The manager chooses yes or no and must give a reason. A reason that looks unfair is pointed out and recorded; the manager can still keep it.
- F22. On yes, Scout drafts an offer. Salary, start date and terms come from the manager, never made up.
- F23. On no, Scout drafts a polite message. All messages are sent by a person.

### Track and explain
- F24. The home screen shows what is waiting for the manager (rules to approve, CVs to fix, flags, decisions), then the jobs.
- F25. Every step records who (person or Scout), when, what and why. Records are added to, never edited.
- F26. For any candidate, an auditor can see the rule version, proof, chat, decision and reason.
- F27. **Ask why:** a question about a candidate is answered only from the saved record, pointing to the entries used. If the record does not say, Scout says so.

### First visit
- F28. A sample job with made-up CVs is ready, clearly labelled, and can be reset (the old copy is archived, not erased).
- F29. On the sample job only, a "Try the chat as this candidate" link opens the chat. It is recorded as a test.

## Non-functional requirements

- **Any role:** nothing is written for one job or industry.
- **Fairness:** name, gender, age, photo and address do not affect results. Location rules are asked in the interview, not guessed from an address. To test: swap these details on one CV, check the hidden text is identical, then make fresh AI calls (no saved results) and compare. This does not prove there is no bias: colleges, career gaps and clubs can still hint.
- **Explainable:** reasons are saved when the decision is made, not generated later, with the model and provider used.
- **Same input, same result:** the same CV checked against the same rule version returns the saved result. Only a failed check can be run again from the pages.
- **Safe input:** text in a CV or chat is information, never an instruction to Scout.
- **Privacy:** CVs and secrets are not committed to git. v0 is an open demo: anyone with the site can see the manager's view and every upload, so only made-up CVs belong in it, and each screen says so.
- **Failures are visible:** an unreadable file or failed AI call is shown and can be retried. It never counts against the candidate.
- **Easy to use:** a new tester can run a job end to end without help.

**Targets** (what was measured is in [docs/test-results.md](docs/test-results.md)): up to 30 CVs per upload; up to 5 MB and 10 pages each, larger refused with a message; one CV screened in under 60 seconds and 30 in under 5 minutes, with progress shown; chat reply in under 10 seconds.

## Not building, and why

- **Voice:** optional, and text is easier to record and check.
- **LinkedIn or web scraping:** terms of service and consent problems.
- **Automatic rejection or hiring, a score given by the AI:** a person decides, and a number from an AI cannot be explained. The match score is counted by code (F15a).
- **Sending email, calendar booking:** setup time, little value here.
- **Login and roles:** none in v0, so a reviewer can try it at once. Anyone types a name, which is recorded and **not verified**. A real version needs proper accounts.
- **Reading scans (OCR):** quotes would be checked against an AI's reading; the manager pastes the text.
- **HR system integrations, e-signature, negotiation:** not needed to show the journey.

## If time runs short

1. **Must be solid:** rules and approval, upload, screening with proof, groups, decision, records.
2. **Keep simple:** advert, apply link, outreach, chat interview, offer draft, sample job, ask why.
3. **Drop first:** visual polish, then free-text "ask why" (the candidate record still shows why).
