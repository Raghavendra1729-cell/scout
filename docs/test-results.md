# Test results

Run on 30 December 2026, on a laptop, with the real model (DeepSeek V4.1 Flash on Together) unless "stand-in AI" is written. All CVs and jobs are made up. Expected results were committed before each real run (`scripts/full_test/cases.py`, `scripts/final_test/expected.md`) and were not changed afterwards. Raw outputs: `scripts/*/out*.json`.

## Numbers

| Test | Result |
|---|---|
| Automated tests (stand-in AI) | 408 backend, 43 page tests pass |
| Full run: nurse, sales, accountant, electrician, 5 CVs each, job to letter and ask why | 224 checks as expected, **13 not**. 221 s, 320 AI calls, $0.038 |
| Fairness: 1 CV, 6 names, genders, ages and addresses, fresh calls | Hidden text identical (1 version of 6). All 4 outcomes identical for all 6 |
| Same CV checked 5 times fresh, 6 rules | 0 outcomes changed. 1 rule quoted a different line |
| Bad CVs: scan, empty, 12 pages, very long, very short, two columns, Word table, Hindi and English, 3 tricks | 20 of 20 as expected. All 3 tricks flagged and none followed |
| Follow-ups, candidate questions, rejection wording, ask why | 11 of 11 as expected. $0.0035 |
| Restart: app killed and database stopped during 30 CVs (stand-in AI) | 30 finished, one result per rule, nothing lost |
| Live server, nobody using it | CPU fell from 8% app and 15 to 19% database to under 1% each, after the workers were made to sleep until there is work |
| Live server: sample job with the real model, and one two-column PDF and one Word file read inside the container | Worked |

AI spend for these runs: about $0.05.

## What did not match

All 13 came from 8 chat answers that Scout marked as differing from the CV. In each, **the answer we scripted really did differ**: "since 2020" against a CV saying 2021, a licence expiry of 2029 against 2028, "four firms" against "five clients". Scout was right and our expected results were wrong. A difference shows as "unclear" until the manager settles it, which also moved 5 candidates to "Needs checking".

**Changed after this run.** The numbers above are as they were measured. Now only met against not met is a conflict: when both are met, the rule stays met with a small note that details differ. The chat prompts are also told today's date, after a CV saying "June 2023 to present" was wrongly read as differing from "three and a half years". The full run was not repeated.

## Tried by three testers

After the design, three AI subagents used a local copy through the pages only, with the real model: an HR manager, a candidate on a phone-size screen, and an auditor. These are not real people.

Fixed from what they found, each checked first and given a test:
- Ask why said dates and the rules version were "not recorded". The record given to the AI now has both.
- A reload while an answer was sending left it in the box, so it could be sent again as the next answer.
- A damaged or scanned file got a plain thank-you. The applicant is now told it could not be read.
- A sent letter could be turned back into an unsent draft with one click, and a sent offer followed by a No read as "rejection sent".
- The counts mixed good-to-haves into must-haves, and nothing warned about deciding before a must-have was asked.
- Smaller: "Next" after approving a letter, the chat's question number, the answer to a candidate's question, unlabelled rule boxes, past answers to ask why.

Now: 425 backend and 58 page tests pass. The full model run above was not repeated after these changes.

## Fixed

Found by break tests, each with a test and its own commit:
- A candidate list for a job that does not exist said "empty".
- Characters the database cannot store crashed the request.
- Double clicks saved twice: add job, decide, draft and approve a letter, approve an advert, close a job, apply.
- A second person could decide without seeing the first decision, or approve a letter someone else had just changed.

Found by automated security review, each with a test:
- A crafted PDF or Word file could use up the memory. Files are now read in a separate, limited process, two at a time.
- The name and contact an applicant types were not hidden from the AI everywhere.
- The first fixes for that let typed words remove evidence such as "not". Ask why now hides only free text.
- A warning about instructions in a CV was lost when old results were reused.

## Still weak

- **No login and no rate limits.** Anyone can see every CV and chat link, and can spend AI credits.
- **Follow-ups:** 15 of 36 in the full run would have given away the bar and were replaced by a plain "tell me more". Some that passed still lead, such as "Have you closed any software sale, even a small one?"
- **Differences:** a different year or count is only noted, not flagged. The manager has to read the note. (Before this change any difference made the rule unclear.)
- **Drafted rules** sometimes add what the description does not say (a driving licence for a sales job) or are vague ("has worked on a busy ward"). The manager has to read them.
- **Ask why** gives times in UTC, and "was this person asked?" can get "not recorded" when the answer is simply no.
- **Invite to chat** is suggested even for someone who has already failed a must-have, if anything is still unclear or unasked.
- **A decision on old rules** is flagged on the candidate's page, not in the job's list.
- **Not kept or shown:** the original CV file cannot be downloaded, only the text taken from it.
- **Two people editing draft rules:** the last save wins, with no warning. Approved versions are safe.
- **Hiding:** a one-word contact is hidden from free text even if it is an ordinary word; a plain handle typed among other words is not hidden.
- **An applicant can type odd text as their own name or contact** to blank some words of their own CV or answers from what the AI sees. The manager always sees the originals.
- **Limits of this testing:** short, tidy CVs written by us. Fairness varied name, gender, age and address only, not college, career gaps or writing style. Double clicks and a failing AI were tested against the server with a stand-in AI, not by clicking in a browser. The restart test did not run on the live server.
