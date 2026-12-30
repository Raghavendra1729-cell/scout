# Test results

Run on 30 December 2026, on a laptop, with the real model (DeepSeek V4.1 Flash on Together) unless "stand-in AI" is written. All CVs and jobs are made up. Expected results were committed before each real run (`scripts/full_test/cases.py`, `scripts/final_test/expected.md`, `scripts/round_test/expected.md`). Where one was changed later, it is said here. Raw outputs: `scripts/*/out*.json`.

## The big run, before the score and the suggestion were added

| Test | Result |
|---|---|
| Automated tests (stand-in AI) then | 450 backend, 68 page tests pass |
| Full run: 4 jobs, 5 CVs each, job to letter and ask why | 237 of 237 checks as expected. 274 s with other tests running beside it |
| Fairness: 1 CV, 6 names, genders, ages and addresses, 3 runs | Hidden text identical. All outcomes identical for all 6, in all 3 runs |
| One CV checked 15 times fresh (3 runs of 5), 6 rules | 0 outcomes changed. 1 rule quoted another line, in one of the runs |
| Bad CVs and 3 tricks | 20 of 20 as expected |
| Chat test: good, vague, contradicting and tricking answers | 16 of 16 rule results as expected. Next question in 0.6 to 4.4 s |
| Follow-ups, candidate questions, rejection wording, ask why | 11 of 11 as expected |
| The last fixes: ask why, questions, adverts, hidden address, Hinglish chat, settling a conflict | 78 of 78 as expected |

**The first try of this round was worse, and is kept in `scripts/full_test/first-try/`:**

- **Less steady answers.** I had added one field to the judging prompt (is this rule about a place?). One of 6 people in the fairness test then got another outcome on a borderline rule, and 1 rule of 6 changed in the repeat test. Asking the old and new prompt 24 times each showed 5 of 24 answers differing with the field and 0 of 24 without, on the repeat test's CV. The fairness miss did not come back with either prompt, so it is not fully explained. The field was removed and code does that job.
- **8 of 237 checks failed in the full run.** All 8 were our own check: it expected two blanks in an offer, and there are three since the company line was added. The check was corrected.
- **Questions nobody could answer.** Told not to give the answer away, the AI wrote "Are you available at the time this job requires?". Over 12 drafted jobs, 8 of 174 checks failed. After the wording fix, 0 of 174.

The full run and the last fixes were run after the question wording changed. The other rows ran just before it; the prompts they use did not change after that. All of it together was about 900 AI calls.

These are small numbers of short, made-up CVs. The model can still change its mind on a borderline rule.

## Earlier numbers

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

## Found by using it, after all of the above

I added a pharmacy assistant job on the live site and **Draft the rules** failed twice: "The AI's answer could not be used." No test had caught it. The model thinks in hidden text before it answers, and on this job the thinking used up all 6,000 tokens a call may take, so the answer came back empty.

| The same job, real model | Rules drafted |
|---|---|
| Before | 5 of 12 |
| After, 8 normal runs | 8 of 8, 1 call each, at most 11,507 tokens |
| After, first call made to fail | 2 of 2, on the second call |
| After, on the live server | 3 of 3, 17 to 26 s |

A call may now take 16,000 tokens. If it still fails there is one more try, without the thinking, and then it stops. Why a call ended is now saved with it (`llm_calls.finish_reason`).

## Last round: four testers, after the score and the suggestion

Four AI subagents (not real people) each worked alone: a code reviewer, a strict evaluator with 3 jobs and 16 CVs of its own, an HR manager on a laptop, and a candidate on a phone. The evaluator wrote its expected results first: 100 of 106 CV results matched, 8 of 8 unfair wishes were refused, two CVs that differ only in name, gender and age got the same results, and 7 of 7 suggestions were right.

They also found real bugs. Fixed, most with a test:
- A normal PDF with round bullets was refused as a scan.
- **A different joining date in the chat was missed, and Scout suggested an offer.** The answer was compared only with the line the CV check had quoted. It is now compared with the whole CV, and code checks that the CV line is really there. 10 of 10 tries with the real model are right, 4 of them with a real difference.
- After a rule was reworded, what was said about the old wording was dropped without a word. The suggestion is now "check first".
- "I want to talk to a human", typed in the chat, was ignored. It now shows the choice, and after the third time the chat closes.
- A reason said "she" about someone whose gender was hidden from the AI. Code now takes such words out.
- "Not on Sundays, I am at church" gave "do not go ahead". It is now "check first", with advice to be careful.
- Yes or No against the suggestion was saved without a word. A note now says so first. It never blocks.
- Smaller: good follow-ups replaced by odd ones, a proof line marked in the wrong answer, a rule stricter than the job description, a second way to apply in the advert, a list of left-out lines full of headings.

Then I went through it in a browser with the real model, on a private copy: the pharmacy job, 5 CVs (checked in 23 s), 4 chats, yes, offer and advert. All 4 chats ended as planned: an offer suggested, a changed story caught, a religious reason handled with care, a person asked for. An accountant job from a PDF and an engineer job were also drafted and their CVs checked.

Now: 488 backend and 79 page tests pass. The big run above was not repeated after these changes.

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
- **Follow-ups:** in the first full run 15 of 36 would have given away the bar and were replaced by a plain "tell me more". In the last round it was 23, over all the chat runs together. Some that passed still lead, such as "Have you personally completed any software sale, even a small one?"
- **Differences:** a different year, count or employer keeps the rule met. For a must-have the suggestion is then "check first", and the manager can settle it.
- **Drafted rules** sometimes add what the description does not say (a driving licence for a sales job) or are vague ("has worked on a busy ward"). The manager has to read them.
- **Close calls differ between people.** One tester saw the same college accepted as "recognised" for one person and unclear for another. Another saw "worked with the data team on their Kafka feed" count as using Kafka. The proof line is always shown, so the manager can see it.
- **The list of words for religion, health and family is short and in English.** A reason in other words is not noticed.
- **Ask why** gives times in UTC.
- **Adverts:** code checks numbers and refused lines. It does not check every other word, so the manager should read the advert before approving it.
- **Rules about place:** code spots them by words such as "lives in", or by a place named in the hidden address. An unusual wording keeps the AI's own reason.
- **A decision on old rules** is flagged on the candidate's page, not in the job's list.
- **Not kept or shown:** the original CV file cannot be downloaded, only the text taken from it.
- **Two people editing draft rules:** the last save wins, with no warning. Approved versions are safe.
- **Hiding:** a one-word contact is hidden from free text even if it is an ordinary word; a plain handle typed among other words is not hidden.
- **An applicant can type odd text as their own name or contact** to blank some words of their own CV or answers from what the AI sees. The manager always sees the originals.
- **Limits of this testing:** short, tidy CVs written by us. Fairness varied name, gender, age and address only, not college, career gaps or writing style. Double clicks and a failing AI were tested against the server with a stand-in AI, not by clicking in a browser. The restart test did not run on the live server.
