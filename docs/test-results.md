# Test results

All CVs and jobs are made up. Expected results were written before each run with the real model
(DeepSeek V4.1 Flash on Together). Where our expectation was the wrong one, it says so. The scripts and raw outputs are in
[`scripts/`](../scripts/README.md). Everything was run on 30 December 2026.

## Now

| Test | Result |
|---|---|
| Automated tests, with a stand-in AI | 512 backend and 91 page tests pass |
| The demo from start to end in a browser, real model: a job from a PDF, 8 CVs, 3 chats, settle, yes, no, letters, ask why, advert, apply on a phone screen, rule change | Every step worked. What it found is under "The last run" |
| Rules with a quality word, such as "good written English": 15 cases, 4 times each | 60 of 60 as expected |

## The big run

Four jobs (nurse, sales, accountant, electrician) with 5 CVs each, from the job to the letter and ask why. The first four rows
were run again at the end, on the finished code. The others are from earlier the same day.

| Test | Result |
|---|---|
| Full run | 237 of 237 checks as expected, in 311 s |
| Fairness: 1 CV with 6 names, genders, ages and addresses, 3 runs | The text the AI judges is identical, and so are all results |
| One unclear CV checked 15 times from the start, 6 rules | 5 rules always got the same result. 1 did not: "Has coached new staff", where the CV says "Guided two interns", was unclear 12 times and met 3 times |
| Bad CVs: scan, empty, 12 pages, very long, very short, two columns, Word table, Hindi and English, 3 tricks | 20 of 20 as expected |
| 30 CVs at once | All done in 26 s: 29 checked, and 1 scan waits for its text |
| Chat with good, vague, contradicting and tricking answers | 16 of 16 rule results as expected. Next question in 0.6 to 4.4 s |
| App killed and database stopped during 30 CVs (stand-in AI) | All 30 finished, nothing lost |
| Live server with nobody using it | Under 1% CPU each for the app and the database |

**The first try was worse**, and is kept in `scripts/full_test/first-try/`:

- One extra field in the judging prompt made borderline answers less steady: 5 of 24 differed, against 0 of 24 without it.
  The field was removed and code does that job. In the fairness test 1 person of 6 had also got another result. That did not
  come back with either prompt, so it is not fully explained.
- 8 of the 237 checks failed because our own check was out of date.
- Told not to give the answer away, the AI wrote questions nobody could answer. Over 12 drafted jobs, 8 of 174 checks failed. After a change of
  wording, 0 of 174.

An earlier full run had 13 results that did not match. In all of them the scripted answer really did differ from the CV
("since 2020" against 2021). Scout was right and our expected results were wrong.

## What the testers found

Seven AI testers used Scout, each in one role: an HR manager, a candidate on a phone, an auditor, a strict evaluator and a code reviewer.
They are not real people. The evaluator wrote its own 16 CVs: 100 of 106 results matched, 8 of 8 unfair wishes were refused
and 7 of 7 suggestions were right. The important bugs they and I found, all fixed:

- **A different joining date in the chat was missed, and Scout suggested an offer.** Answers are now compared with the whole
  CV, and code checks that the CV line is really there.
- **Drafting the rules failed twice on the live site.** The model used up its token limit by thinking. The limit is higher now,
  and there is one second try without the thinking, never a third. Before: 5 of 12 drafts worked. After: 8 of 8.
- "I want to talk to a human", typed in the chat, was ignored.
- "Not on Sundays, I am at church" gave "do not go ahead". It is now "check first", with advice to be careful.
- A reason said "she" about someone whose gender was hidden from the AI.
- A normal PDF with round bullets was refused as a scan.
- After a rule was reworded, answers about the old wording were dropped without a word.
- Ask why said that dates and the rules version were "not recorded".
- Double clicks saved things twice, and two people could overwrite each other's decision without seeing it.

Security reviews found, each now with a test: a crafted file could use up the memory, an applicant's typed name could remove
words such as "not" from the evidence, and a short "yes" to one question could have been used as proof for another.

## The last run

- **One-word skills were thrown away.** With "Tally" on its own line in a skills list, the AI quoted just that word, and code
  refused it as too short to be proof. The rule became unclear. Curly quotes and long dashes caused the same. Found by a code
  review, fixed, and tried with 3 new CVs, 2 of them with such lists: all as expected.
- **Scout asked about languages twice and forgot the first answer.** Two rules were about languages, and each was judged on its
  own question only. Now the whole chat counts for every rule, and the AI sees earlier answers before it asks more. The same
  chat went from 13 questions to 10, and both rules came out right.
- **Self-praise counted as proof.** "Very good English" in a CV was accepted for "good written English", 3 times out of 3. Now
  only real work counts. The first wording of this fix broke another case (a tool named in a skills list), so it was tested
  again until all 15 cases were right.
- Headings such as "Pay" were listed as lines left out of the rules.

After that run, two more jobs were tried (HR business partner, backend engineer), with 6 longer and less tidy CVs. Fixed:

- **Ask why did not know which AI model checked the CV**, or that personal details were hidden from it, though both were saved.
- **The main duties of a job were left out of the rules**, so nobody was asked about them. One or two now become good-to-have
  rules. The first wording left a short sales job with no must-have at all, so it was changed. Then 7 jobs were drafted 3 times
  each: every draft had a must-have.

## Still weak

- **No login and no rate limits.** Anyone can see every CV and chat link, and can spend the AI credits.
- **Close calls can differ.** The same shop assistant's experience was "not met" for one wording of the rule and "unclear" for
  another, and "Guided two interns" was read both ways (see the big run). An earlier version of the prompt gave the same answer
  15 times out of 15 there. In Scout a result is saved and used again for the same CV and rules, so it does not change by
  itself, and the proof line is always shown so that the manager can judge.
- **Follow-ups:** many would give the answer away, so code replaces them with a plain "can you tell me more". Some that pass
  still lead a little.
- **Drafted rules** sometimes add what the description does not say, or are vague. The manager has to read them.
- **Adverts:** code checks numbers and refused lines, not every other word. The manager approves the text.
- **The word list for religion, health and family is short and in English.** A reason in other words is not noticed.
- **Place rules** are spotted by words such as "lives in". An unusual wording keeps the AI's own reason.
- **Typed names:** an applicant can type an odd name or contact and so blank words of their own CV for the AI. The manager
  always sees the original.
- **Two people editing draft rules:** the last save wins, with no warning. Approved versions are safe.
- **The original file cannot be downloaded**, only the text taken from it is shown.
- **Our CVs are short and tidy.** Fairness was tested for name, gender, age and address only, not for college, career gaps or
  writing style.
