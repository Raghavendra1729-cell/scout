import { useEffect, useState } from 'react'
import * as api from '../api.js'
import { Action, Button, Copy, GROUPS, OUTCOMES, Outcome, Problem, Tally, cap, when } from '../ui.jsx'

const CHOICES = { yes: 'Yes', no: 'No' }
const SOURCES = { cv: 'From the CV', chat: 'Said in chat', manager: 'Settled by the manager' }
const CHAT = {
  invited: 'Invited. The candidate has not started yet.',
  started: 'The candidate has started and not finished.',
  finished: 'Finished. The answers have not been assessed yet.',
  assessed: 'Finished. The answers are in the results above.',
  'wants person': 'The candidate asked for a person instead. Please contact them.',
}
const WHAT = {
  'job added': () => 'added the job',
  'rules approved': (e) => `approved rules version ${e.version}`,
  'cv uploaded': (e) => `uploaded ${e.file_name || 'the CV'}`,
  applied: (e) => `applied with ${e.file_name || 'a CV'}`,
  'cv unreadable': () => 'could not read the CV',
  'text pasted': () => 'pasted the text of the CV',
  'cv checked': (e) => `checked the CV against rules version ${e.version ?? '?'}`,
  'cv check failed': () => 'could not finish the check',
  'check interrupted': () => 'was cut off while checking',
  'retry requested': () => 'asked for the check to be tried again',
  decided: (e) => `decided ${CHOICES[e.choice]}`,
  'invited to chat': () => 'made a chat invitation',
  'chat started': () => 'started the chat',
  'chat finished': () => 'finished the chat',
  'letter drafted': () => 'drafted a letter',
  'asked why': () => 'asked a question about the record',
  'letter edited': () => 'edited the letter',
  'letter approved': () => 'approved the letter',
  'letter marked as sent': () => 'marked the letter as sent',
  'follow-up not asked': () => 'wrote a follow-up question and did not ask it',
  'follow-up replaced': () => 'replaced a follow-up that gave the answer away',
  'candidate asked a question': () => 'asked the hiring team a question',
  'asked for a person': () => 'asked for a person instead of the chat',
  'chat assessed': () => 'assessed the chat answers',
  'conflict settled': () => 'settled a difference between the CV and the chat',
  'reason warned': () => 'warned that a decision reason may be unfair',
}
const css = (outcome) => outcome.replace(' ', '-')

// Which part of the page the next step is in.
function place(next) {
  if (/differ/.test(next)) return '#results'
  if (/chat|person/.test(next)) return '#chat'
  if (/decision/.test(next)) return '#decision'
  if (/offer|rejection/.test(next)) return '#letter'
  return '#check'
}

/** The short answer, before any detail. */
function Verdict({ candidate }) {
  const { group, results, decisions, next, to_ask: toAsk = [] } = candidate
  if (!group) return null
  const musts = results.filter((r) => r.kind === 'must').map((r) => r.outcome) // extras are counted apart
  const count = (outcome) => musts.filter((o) => o === outcome).length
  return (
    <div className={`verdict ${group}`}>
      <p>{GROUPS[group]}</p>
      <p>
        <Tally outcomes={musts} />
        {`Must-haves: ${count('met')} met, ${count('not met')} not met, ${count('unclear')} unclear`}
        {candidate.good_total > 0 && `. ${candidate.good_met} of ${candidate.good_total} good-to-haves met`}
      </p>
      {toAsk.length > 0 && <p>{toAsk.length === 1 ? '1 rule is' : `${toAsk.length} rules are`} still to be asked in the interview.</p>}
      {decisions?.length > 0 && (
        <p>
          <strong>Decision: {CHOICES[decisions[0].choice]}</strong>
          {candidate.latest_version > decisions[0].version && `, made on rules version ${decisions[0].version}. The rules have changed since.`}
        </p>
      )}
      {next && <p>Next: {candidate.next_is_yours ? <a href={place(next)}>{cap(next)}</a> : cap(next)}</p>}
    </div>
  )
}

function Line({ quote, outcome }) {
  return quote ? <q className={`pasted ${css(outcome)}`}>{quote}</q> : <span className="hint">No line proves it.</span>
}

function Settle({ onSave }) {
  const [outcome, setOutcome] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function save(event) {
    event.preventDefault()
    if (!outcome || !reason.trim()) return setError('Choose one and say why.')
    setBusy(true)
    setError('')
    try {
      await onSave(outcome, reason)
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  return (
    <form onSubmit={save} className="warning">
      {[['met', 'It is met'], ['not met', 'It is not met']].map(([value, label]) => (
        <label className="check" key={value}>
          <input type="radio" name="settle" checked={outcome === value} onChange={() => setOutcome(value)} /> {label}
        </label>
      ))}
      <label>
        Why
        <input value={reason} maxLength={2000} onChange={(e) => setReason(e.target.value)} />
      </label>
      <Problem>{error}</Problem>
      <Button busy={busy} working="Saving…">Settle it</Button>
    </form>
  )
}

function Results({ candidate, onSettle }) {
  return (
    <section id="results">
      <h2>Each rule, and the proof</h2>
      <table>
        <thead>
          <tr><th>Result and rule</th><th>Why</th><th>Their words</th></tr>
        </thead>
        <tbody>
          {candidate.results.map((result, index) => (
            <tr key={result.rule_id ?? index}>
              <td>
                <Outcome value={result.outcome} />
                <span className="rule-text">{result.rule}</span>
                <span className="hint">{result.kind === 'must' ? 'Must have' : 'Good to have'}</span>
              </td>
              <td>
                {result.reason}
                {result.flag && <div className="flag">⚠ {result.flag}</div>}
                {result.kept_from && <div className="hint">Kept from the check for rules version {result.kept_from}: the wording of the rule did not change.</div>}
                {result.conflict && <Settle onSave={(outcome, reason) => onSettle(result.rule_id, outcome, reason)} />}
              </td>
              <td>
                {result.conflict ? (
                  ['cv', 'chat'].map((source) => (
                    <p key={source}>
                      <strong>{SOURCES[source]}: {OUTCOMES[result[source].outcome]}</strong><br />
                      <Line quote={result[source].quote} outcome={result[source].outcome} />
                    </p>
                  ))
                ) : (
                  <>
                    <div className="hint">{SOURCES[result.source ?? 'cv']}</div>
                    <Line quote={result.quote} outcome={result.outcome} />
                    {result.differs && (
                      <p className="hint plain-quote">
                        The chat gives different details. {result.chat.quote ? <q>{result.chat.quote}</q> : result.chat.reason}
                      </p>
                    )}
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint">Every line shown is really in the CV or the chat. Whether it proves the rule is for you to judge.</p>
      {candidate.to_ask?.length > 0 && (
        <>
          <h3>To be asked in the interview</h3>
          <ul>
            {candidate.to_ask.map((item) => (
              <li key={item.rule}><span>{item.rule}</span> <span className="hint">{item.question}</span></li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

function Interview({ chat, sample, onInvite, onAssess }) {
  const link = chat && window.location.origin + chat.path
  const open = chat && ['invited', 'started'].includes(chat.status)
  return (
    <section id="chat">
      <h2>Chat interview</h2>
      {chat ? <p>{CHAT[chat.status]}</p> : <p className="hint">Scout asks the approved questions by chat. You get their answers in their own words.</p>}
      {chat?.warning && <p className="warning">{chat.warning}</p>}
      {open && (sample ? (
        <div className="panel">
          <p>This is the sample job, so you can answer as the candidate. It opens in a new tab: come back here and reload when you finish.</p>
          <a href={chat.path} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>Try the chat as this candidate</a>
        </div>
      ) : (
        <div className="panel">
          <p>Send this private link to the candidate. Scout does not send it for you.</p>
          <p><span>{link}</span></p>
          <Copy text={link}>Copy chat link</Copy>
          <p className="hint">On this public demo, anyone who can see this page can see the link.</p>
        </div>
      ))}
      {chat?.status === 'finished' && <Action working="Reading the answers…" run={onAssess}>Assess the answers</Action>}
      {(!chat || ['assessed', 'wants person'].includes(chat.status)) && (
        <Action className={chat ? 'quiet' : undefined} working="Making the link…" run={onInvite}>
          {chat ? 'Invite again (new questions only)' : 'Invite to chat'}
        </Action>
      )}
      {chat?.messages.length > 0 && (
        <details>
          <summary>The full chat</summary>
          {chat.messages.map((message, index) => (
            <div key={index} className={message.from === 'scout' ? 'bubble' : 'bubble mine'}>
              <span className="who">{message.from === 'scout' ? 'Scout' : 'Candidate'}</span>
              <span className="pasted">{message.text}</span>
              {message.reason && <div className="hint">Why this follow-up: {message.reason}</div>}
            </div>
          ))}
        </details>
      )}
    </section>
  )
}

function Decision({ decisions = [], latest, unasked = [], onSave }) {
  const [choice, setChoice] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [warning, setWarning] = useState('')
  const [saved, setSaved] = useState(false)
  const [current, ...earlier] = decisions

  async function save(event, keep = false) {
    event.preventDefault()
    if (!choice) return setError('Choose yes or no.')
    if (!reason.trim()) return setError('Write the reason for your decision.')
    setBusy(true)
    setError('')
    setSaved(false)
    try {
      const found = await onSave(choice, reason, keep)
      setWarning(found ?? '')
      if (!found) {
        setChoice('')
        setReason('')
        setSaved(true)
      }
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  const form = (
    <form onSubmit={save}>
      {!current && <p>Should this person go ahead?</p>}
      {Object.entries(CHOICES).map(([value, label]) => (
        <label className="check" key={value}>
          <input type="radio" name="choice" checked={choice === value} onChange={() => setChoice(value)} /> {label}
        </label>
      ))}
      <label>
        Reason
        <textarea rows="2" maxLength={2000} placeholder="What in the results made you decide this?" value={reason}
          onChange={(e) => { setReason(e.target.value); setWarning('') }} />
      </label>
      <Problem>{error}</Problem>
      {warning ? (
        <div className="warning">
          <p><strong>This reason may be unfair, so it is not saved yet.</strong> {warning}</p>
          <p>Change the reason above, or keep it. Either way the warning stays in the record.</p>
          <Button type="button" className="quiet" busy={busy} working="Saving…" onClick={(e) => save(e, true)}>Keep this reason and save</Button>
        </div>
      ) : (
        <Button busy={busy} working="Checking the reason…">Save decision</Button>
      )}
    </form>
  )

  return (
    <section id="decision">
      <h2>Your decision</h2>
      {current && (
        <p className="panel">
          <strong>Decided {CHOICES[current.choice]} by {current.decided_by}</strong> on {when(current.decided_at)}, on rules version {current.version}.
          <br />{current.reason}
        </p>
      )}
      {saved && <p role="status">Decision saved. You can draft the letter below.</p>}
      {unasked.length > 0 && (
        <p className="warning">
          {`A must-have has not been asked yet: ${unasked.map((item) => item.rule.replace(/\.$/, '')).join('; ')}. Invite them to chat first, or decide anyway.`}
        </p>
      )}
      {current && latest > current.version && (
        <p className="warning">The rules changed after this decision. It was made on version {current.version}.</p>
      )}
      {earlier.map((d) => (
        <p className="hint" key={d.decided_at + d.reason}>Earlier: {CHOICES[d.choice]} by {d.decided_by} on {when(d.decided_at)}. {d.reason}</p>
      ))}
      {current ? <details><summary>Change the decision</summary>{form}</details> : form}
    </section>
  )
}

const LETTERS = { offer: 'offer', rejection: 'rejection letter' }
const TERMS = [['company', 'Company name'], ['salary', 'Salary'], ['start_date', 'Start date'], ['terms', 'Other terms']]

function Letter({ candidateId, choice, letter, reload }) {
  const [terms, setTerms] = useState({ company: '', salary: '', start_date: '', terms: '' })
  const [text, setText] = useState(letter?.text ?? '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const kind = choice === 'yes' ? 'offer' : 'rejection'

  useEffect(() => setText(letter?.text ?? ''), [letter?.id, letter?.text])

  async function act(name, action) {
    setBusy(name)
    setError('')
    try {
      await action()
      await reload()
    } catch (problem) {
      setError(problem.message)
    }
    setBusy('')
  }

  // What is on screen is saved first, so what is approved is what the manager sees.
  const approve = () => act('approve', async () => {
    if (text !== letter.text) await api.editLetter(letter.id, text)
    await api.approveLetter(letter.id, text)
  })

  const draftForm = (
    <>
      {letter?.out_of_date && <p className="warning">The decision changed, so the earlier {LETTERS[letter.kind]} cannot be used.</p>}
      {kind === 'offer' && <p className="hint">Anything you leave empty shows as a blank in the letter.</p>}
      {kind === 'offer' && TERMS.map(([key, label]) => (
        <label key={key}>
          {label}
          <input value={terms[key]} onChange={(e) => setTerms({ ...terms, [key]: e.target.value })} />
        </label>
      ))}
      <Button type="button" className={letter?.sent_by ? 'quiet' : undefined} busy={busy === 'draft'} working="Drafting…"
        onClick={() => act('draft', () => api.draftLetter(candidateId, terms))}>
        {kind === 'offer' ? 'Draft the offer' : 'Draft the rejection'}
      </Button>
    </>
  )

  return (
    <section id="letter">
      <h2>{kind === 'offer' ? 'Offer' : 'Rejection letter'}</h2>
      {letter?.sent_by && letter.kind !== kind && (
        <p className="warning">{`${letter.kind === 'offer' ? 'An offer' : 'A rejection'} was already marked as sent, before the decision changed.`}</p>
      )}
      {(!letter || letter.out_of_date || (letter.sent_by && letter.kind !== kind)) && draftForm}
      {letter?.sent_by && letter.kind === kind && <details><summary>Write a new one</summary>{draftForm}</details>}
      {letter && !letter.out_of_date && (
        <>
          <label>
            Letter
            <textarea rows="12" value={text} readOnly={!!letter.sent_by} onChange={(e) => setText(e.target.value)} />
          </label>
          {letter.sent_by ? (
            <p role="status">Marked as sent by {letter.sent_by}.</p>
          ) : (
            <>
              <p className="hint">
                {!letter.approved_by ? 'Read it, change what you like, then approve. Scout does not send anything.'
                  : text !== letter.text ? 'You changed it after approving. Press Approve again.'
                    : `Approved by ${letter.approved_by}. Copy it into your own email, send it, then press I have sent it.`}
              </p>
              <div className="buttons">
                <Button type="button" className={letter.approved_by ? 'quiet' : undefined} busy={busy === 'approve'} working="Approving…" onClick={approve}>Approve</Button>
                {letter.approved_by && text === letter.text && (
                  <>
                    <Copy text={text}>Copy letter</Copy>
                    <Button type="button" busy={busy === 'sent'} working="Saving…" onClick={() => act('sent', () => api.letterSent(letter.id))}>I have sent it</Button>
                  </>
                )}
              </div>
            </>
          )}
        </>
      )}
      <Problem>{error}</Problem>
    </section>
  )
}

function AskWhy({ candidateId }) {
  const [question, setQuestion] = useState('')
  const [found, setFound] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function ask(event) {
    event.preventDefault()
    if (!question.trim()) return setError('Write a question first.')
    setBusy(true)
    setError('')
    setFound(null)
    try {
      setFound(await api.askWhy(candidateId, question))
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  return (
    <section id="ask">
      <h2>Ask why</h2>
      <p className="hint">Answered only from the saved record, with the entries it used. For example: who decided, and why? Times in answers are UTC.</p>
      <form onSubmit={ask}>
        <label>Your question<input value={question} maxLength={500} onChange={(e) => setQuestion(e.target.value)} /></label>
        <Button className="quiet" busy={busy} working="Reading the record…">Ask</Button>
      </form>
      <Problem>{error}</Problem>
      {found && (
        <div className="panel">
          {found.warning && <p className="warning">{found.warning}</p>}
          <p>{found.answer}</p>
          {found.entries.length > 0 && (
            <ul>{found.entries.map((entry) => <li key={entry.number}>{entry.text}</li>)}</ul>
          )}
        </div>
      )}
    </section>
  )
}

function History({ entries = [] }) {
  if (!entries.length) return null
  return (
    <section>
      <details>
        <summary>History: who did what, when and why</summary>
        <ol aria-label="History" className="history">
          {entries.map((entry, index) => (
            <li key={index}>
              <span className="hint">{when(entry.at)}</span> {entry.actor} {(WHAT[entry.action] ?? (() => entry.action))(entry)}
              {entry.question && <div><q>{entry.question}</q></div>}
              {entry.answer && <div>Answer given: {entry.answer}</div>}
              {entry.why && <div>{entry.why}</div>}
              {entry.results && (
                <details>
                  <summary>What that check found</summary>
                  <ul>
                    {entry.results.map((r) => (
                      <li key={r.rule}>
                        {r.rule}: <strong>{OUTCOMES[r.outcome]}</strong>. {r.reason} {r.quote && <q>{r.quote}</q>} {r.flag && <span className="flag">⚠ {r.flag}</span>}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </li>
          ))}
        </ol>
      </details>
    </section>
  )
}

export default function Candidate({ id }) {
  const [candidate, setCandidate] = useState(null)
  const [error, setError] = useState('')
  const [pasted, setPasted] = useState('')
  const [pasting, setPasting] = useState(false)

  const load = () => api.getCandidate(id).then(setCandidate)
  const reloadOrSay = () => load().catch((problem) => setError(`${problem.message} Reload the page to try again.`))

  useEffect(() => {
    reloadOrSay()
  }, [id])

  // While the check is waiting or running, look again every couple of seconds.
  const pending = candidate?.status === 'waiting' || candidate?.status === 'in progress'
  useEffect(() => {
    if (!pending) return
    const timer = setTimeout(reloadOrSay, 2000)
    return () => clearTimeout(timer)
  }, [candidate])

  // Does something on the server, then shows the page as it now is, whether it worked or not.
  const then = (action) => async () => {
    try {
      await action()
    } finally {
      await load()
    }
  }

  async function paste(event) {
    event.preventDefault()
    setPasting(true)
    setError('')
    try {
      await then(() => api.pasteText(id, pasted))()
    } catch (problem) {
      setError(problem.message)
    }
    setPasting(false)
  }

  if (!candidate) return error ? <Problem>{error}</Problem> : <p>Loading…</p>

  const { status, version, latest_version: latest } = candidate

  return (
    <>
      <p><a href={`/jobs/${candidate.job_id}`}>← {candidate.job_title}</a></p>
      <h1>{candidate.name || candidate.file_name}</h1>
      <p className="hint">
        From {candidate.file_name}, checked against rules version {version}.
        {candidate.pasted_by && ` The text was pasted by ${candidate.pasted_by}, not read from the file.`}
        {candidate.applied_contact && ` Applied through the link. Contact: ${candidate.applied_contact}`}
      </p>
      {latest > version && <p className="warning">The rules are now version {latest}. This result is for version {version}.</p>}
      <Problem>{error}</Problem>

      {status === 'needs text' && (
        <div className="warning" id="check">
          <p><strong>This CV could not be read, so there is no result.</strong> It has not been judged.</p>
          <p>{candidate.error} Open the file yourself and paste its text here.</p>
          <form onSubmit={paste}>
            <label>
              Paste the text of the CV
              <textarea rows="10" value={pasted} onChange={(e) => setPasted(e.target.value)} />
            </label>
            <Button busy={pasting} working="Saving…">Check this text</Button>
          </form>
        </div>
      )}

      {status === 'failed' && (
        <div className="warning" id="check">
          <p><strong>The check did not finish.</strong> This is not a judgement on the candidate.</p>
          <p>{candidate.error}</p>
          <Action working="Trying again…" run={then(() => api.retryCheck(id))}>Try again</Action>
        </div>
      )}

      {pending && <p className="panel" role="status">{status === 'waiting' ? 'This CV is waiting to be checked.' : 'This CV is being checked.'} The page updates by itself.</p>}

      {status === 'done' && (
        <>
          {candidate.warnings.map((warning) => <p className="warning" key={warning}>{warning}</p>)}
          <Verdict candidate={candidate} />
          <Results candidate={candidate} onSettle={async (ruleId, outcome, reason) => {
            await api.resolve(id, ruleId, outcome, reason, candidate.seen)
            await load()
          }} />
          <Interview chat={candidate.chat} sample={candidate.is_sample}
            onInvite={then(() => api.invite(id))} onAssess={then(() => api.assessChat(id))} />
        </>
      )}

      <Decision decisions={candidate.decisions} latest={latest} unasked={candidate.to_ask?.filter((item) => item.kind === 'must')}
        onSave={async (choice, reason, keep) => {
          const answer = await api.decide(id, choice, reason, candidate.seen, keep)
          if (!answer.warning) await load()
          return answer.warning
        }} />

      {candidate.decisions?.length > 0 && (
        <Letter candidateId={id} choice={candidate.decisions[0].choice} letter={candidate.letter} reload={load} />
      )}

      <AskWhy candidateId={id} />

      <History entries={candidate.history} />

      {(candidate.cv_text || candidate.hidden_text) && (
        <section>
          {candidate.cv_text && (
            <details>
              <summary>The CV as read</summary>
              <p className="hint">The text Scout took from the file, to check any quoted line against. Contact details, address, age and gender are left out.</p>
              <p className="pasted panel">{candidate.cv_text}</p>
            </details>
          )}
          {candidate.hidden_text && (
            <details>
              <summary>What the AI saw</summary>
              <p className="hint">Personal details are replaced by markers such as [NAME_1]. Check that nothing was missed.</p>
              <p className="pasted panel">{candidate.hidden_text}</p>
            </details>
          )}
        </section>
      )}
    </>
  )
}
