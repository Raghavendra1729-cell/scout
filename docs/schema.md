# Scout: database

Postgres. Every table has `id` and `created_at`. **Add-only** tables are marked ★.

| Table | Main columns |
|---|---|
| `jobs` | title, description, intake (questions, answers, refused, left out), apply_token, is_sample, archived, closed_at |
| `rule_versions` ★ | job, number, approved_by, approved_at |
| `rules` ★ | rule_version, key, kind (must / good), text, main_question, ask_only |
| `candidates` | job, name, contact, applicant_name and applicant_contact (typed on the apply page), file_name, file_path, read_warning, text, text_source (file / pasted), pasted_by, markers, invite_token |
| `screenings` | candidate, rule_version, status (waiting / in progress / done / failed / needs text), tries, hidden_text, hidden_hash, model, provider, prompt_version, reused_from, error, warnings |
| `results` ★ | candidate, rule, outcome (met / not met / unclear), quote, hidden_quote (as the AI saw it), **reason**, source (cv / chat / manager), screening or **message**, flag, set_by |
| `interviews` | candidate, rule_version, status, consent_at, is_test |
| `messages` ★ | interview, sender, text, rule, follow_up_reason |
| `decisions` ★ | candidate, rule_version, choice (yes / no), reason, decided_by |
| `drafts` | job, candidate, kind (rules / advert / outreach / offer / rejection), text, rules, terms, approved_by, approved_at, sent_by, sent_at |
| `events` ★ | job, candidate, actor, action, details, why. For a decision, `details` hold the match score, its points and the suggestion as they were shown |
| `llm_calls` ★ | purpose, model, provider, input_tokens, output_tokens, finish_reason, ok |

Rules drafted but not yet approved are kept in `drafts`; `rule_versions` and `rules` are written on approval.

## Reason and proof

- `reason` is one short sentence, returned by the AI **in the same call** as the outcome. It is never generated later.
- It is the model's stated reason. Code can check the quote exists, but not that the reason is right.
- A chat result points to the message it came from, and the quote is checked against that message.

## Current result

Code works this out per candidate and rule. It is not simply the newest row.

1. A manager's resolution wins.
2. If one of CV and chat says met and the other not met, it is a **conflict**, grouped as "needs checking". Different details alone (another year or employer) keep the result and the score, but for a must-have the suggestion becomes *check first* until the manager settles it.
3. If the CV was unclear, the chat result is used.
4. Otherwise the CV result stands. A vague chat answer does not undo it.

Chat results belong to the exact wording of a rule, so they stay when other rules change.

## Same CV, same result

Within a job, the same CV text and the same rule wording keep their saved result (`reused_from`, `carried_from`), even if the model or a prompt changed since. The test that checks one CV five times uses a new job each time, so each check is a fresh call.

## Add-only, enforced by Postgres

- A trigger on each ★ table refuses `UPDATE`, `DELETE` and `TRUNCATE`.
- The app logs in as a user that does not own the tables and has only read and insert rights on them, so it cannot switch the trigger off.
- **Limit:** whoever administers the database or server can still change anything. This protects against bugs and app misuse, not against an admin.

So nothing is wiped: resetting the sample job archives it and makes a fresh copy.

Added while building: `results.carried_from` (kept because the rule did not change), `results.differs` (the chat gave different details from the CV), `interviews.rule_ids` (the questions this chat asks) and `interviews.warning`.
