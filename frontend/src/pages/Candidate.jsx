import { useEffect, useState } from 'react'
import * as api from '../api.js'

const OUTCOMES = { met: 'Met', 'not met': 'Not met', unclear: 'Unclear' }
const CHOICES = { yes: 'Yes', no: 'No' }
const SOURCES = { cv: 'From the CV', chat: 'Said in chat', manager: 'Settled by the manager' }
const CHAT = {
  invited: 'Invited. The candidate has not started yet.',
  started: 'The candidate has started and not finished.',
  finished: 'Finished. The answers have not been assessed yet.',
  assessed: 'Finished. The answers are in the results above.',
  'wants person': 'The candidate asked for a person instead. Please contact them.',
}
const when = (value) => new Date(value).toLocaleString()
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
}

function Decision({ decisions = [], latest, onSave }) {
  const [choice, setChoice] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [warning, setWarning] = useState('')
  const [current, ...earlier] = decisions

  async function save(event, keep = false) {
    event.preventDefault()
    if (!choice) return setError('Choose yes or no.')
    if (!reason.trim()) return setError('Write the reason for your decision.')
    setBusy(true)
    setError('')
    try {
      const found = await onSave(choice, reason, keep)
      setWarning(found ?? '')
      if (!found) {
        setChoice('')
        setReason('')
      }
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  return (
    <section>
      <h2>Your decision</h2>
      {current && (
        <p className="box">
          <strong>Decided {CHOICES[current.choice]} by {current.decided_by}</strong> on {when(current.decided_at)}.
          <br />{current.reason}
        </p>
      )}
      {current && latest > current.version && (
        <p className="warning">The rules changed after this decision. It was made on version {current.version}.</p>
      )}
      {earlier.map((d) => (
        <p className="hint" key={d.decided_at + d.reason}>Earlier: {CHOICES[d.choice]} by {d.decided_by} on {when(d.decided_at)}. {d.reason}</p>
      ))}
      <form onSubmit={save}>
        <p>{current ? 'Change the decision:' : 'Should this person go ahead?'}</p>
        {Object.entries(CHOICES).map(([value, label]) => (
          <label className="check" key={value}>
            <input type="radio" name="choice" checked={choice === value} onChange={() => setChoice(value)} /> {label}
          </label>
        ))}
        <label>
          Reason
          <textarea rows="2" maxLength={2000} value={reason} onChange={(e) => { setReason(e.target.value); setWarning('') }} />
        </label>
        {error && <p role="alert">{error}</p>}
        {warning ? (
          <div className="warning">
            <p><strong>This reason may be unfair, so it is not saved yet.</strong> {warning}</p>
            <p>Change the reason above, or keep it. Either way the warning stays in the record.</p>
            <button type="button" className="quiet" disabled={busy} onClick={(e) => save(e, true)}>Keep this reason and save</button>
          </div>
        ) : (
          <button disabled={busy}>Save decision</button>
        )}
      </form>
    </section>
  )
}

function Line({ quote }) {
  return quote ? <q className="pasted">{quote}</q> : <span className="hint">No line</span>
}

function Settle({ onSave }) {
  const [outcome, setOutcome] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')

  async function save(event) {
    event.preventDefault()
    if (!outcome || !reason.trim()) return setError('Choose one and say why.')
    try {
      await onSave(outcome, reason)
    } catch (problem) {
      setError(problem.message)
    }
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
      {error && <p role="alert">{error}</p>}
      <button>Settle it</button>
    </form>
  )
}

function Interview({ chat, sample, busy, onInvite, onAssess }) {
  const link = chat && window.location.origin + chat.path
  return (
    <section>
      <h2>Chat interview</h2>
      {chat && <p>{CHAT[chat.status]}</p>}
      {chat?.warning && <p className="warning">{chat.warning}</p>}
      {chat && ['invited', 'started'].includes(chat.status) && (
        <p className="box">
          {sample ? 'This is the sample job, so you can answer as the candidate.' : 'Send this private link to the candidate:'}<br />
          {sample
            ? <a href={chat.path} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>Try the chat as this candidate</a>
            : <span>{link}</span>}
          {!sample && <><br /><span className="hint">On this public demo, anyone who can see this page can see the link.</span></>}
        </p>
      )}
      {chat?.status === 'finished' && <button disabled={busy} onClick={onAssess}>Assess the answers</button>}
      {(!chat || ['assessed', 'wants person'].includes(chat.status)) && (
        <button className={chat ? 'quiet' : undefined} disabled={busy} onClick={onInvite}>
          {chat ? 'Invite again (new questions only)' : 'Invite to chat'}
        </button>
      )}
      {chat?.messages.length > 0 && (
        <details>
          <summary>The full chat</summary>
          {chat.messages.map((message, index) => (
            <p key={index} className="box">
              <span className="hint">{message.from === 'scout' ? 'Scout' : 'Candidate'}</span><br />
              <span className="pasted">{message.text}</span>
              {message.reason && <><br /><span className="hint">Why this follow-up: {message.reason}</span></>}
            </p>
          ))}
        </details>
      )}
    </section>
  )
}

const LETTERS = { offer: 'offer', rejection: 'rejection letter' }

function Letter({ candidateId, choice, letter, reload }) {
  const [terms, setTerms] = useState({ company: '', salary: '', start_date: '', terms: '' })
  const [text, setText] = useState(letter?.text ?? '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const kind = choice === 'yes' ? 'offer' : 'rejection'

  useEffect(() => setText(letter?.text ?? ''), [letter?.id, letter?.text])

  async function act(action) {
    setBusy(true)
    setError('')
    try {
      await action()
      await reload()
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  // What is on screen is saved first, so what is approved is what the manager sees.
  const approve = () => act(async () => {
    if (text !== letter.text) await api.editLetter(letter.id, text)
    await api.approveLetter(letter.id, text)
  })

  return (
    <section>
      <h2>{kind === 'offer' ? 'Offer' : 'Rejection letter'}</h2>
      {(!letter || letter.out_of_date || letter.sent_by) && (
        <>
          {letter?.out_of_date && <p className="warning">The decision changed, so the earlier {LETTERS[letter.kind]} cannot be used.</p>}
          {kind === 'offer' && [['company', 'Company name'], ['salary', 'Salary'], ['start_date', 'Start date'], ['terms', 'Other terms']].map(([key, label]) => (
            <label key={key}>
              {label}
              <input value={terms[key]} onChange={(e) => setTerms({ ...terms, [key]: e.target.value })} />
            </label>
          ))}
          <button className={letter?.sent_by ? 'quiet' : undefined} disabled={busy} onClick={() => act(() => api.draftLetter(candidateId, terms))}>
            {kind === 'offer' ? 'Draft the offer' : 'Draft the rejection'}
          </button>
        </>
      )}
      {letter && !letter.out_of_date && (
        <>
          <label>
            Letter
            <textarea rows="12" value={text} readOnly={!!letter.sent_by} onChange={(e) => setText(e.target.value)} />
          </label>
          {letter.sent_by ? (
            <p>Marked as sent by {letter.sent_by}.</p>
          ) : (
            <p>
              <button disabled={busy} onClick={approve}>Approve</button>{' '}
              {letter.approved_by && text === letter.text && (
                <button disabled={busy} onClick={() => act(() => api.letterSent(letter.id))}>I have sent it</button>
              )}
              {letter.approved_by && <span className="hint"> Approved by {letter.approved_by}. </span>}
              <span className="hint">Scout does not send anything: copy the letter into your own email.</span>
            </p>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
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
    <section>
      <h2>Ask why</h2>
      <form onSubmit={ask}>
        <label>Your question<input value={question} maxLength={500} onChange={(e) => setQuestion(e.target.value)} /></label>
        <button className="quiet" disabled={busy}>{busy ? 'Reading the record…' : 'Ask'}</button>
      </form>
      <p className="hint">Answered only from the saved record. Check the entries it points to.</p>
      {error && <p role="alert">{error}</p>}
      {found && (
        <div className="box">
          {found.warning && <p className="warning">{found.warning}</p>}
          <p>{found.answer}</p>
          {found.entries.length > 0 && (
            <ul>{found.entries.map((entry) => <li key={entry.number}><span className="hint">Entry {entry.number}:</span> <span>{entry.text}</span></li>)}</ul>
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
      <h2>History</h2>
      <ol aria-label="History">
        {entries.map((entry, index) => (
          <li key={index}>
            <span className="hint">{when(entry.at)}</span> {entry.actor} {(WHAT[entry.action] ?? (() => entry.action))(entry)}
            {entry.question && <div><q>{entry.question}</q></div>}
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
    </section>
  )
}

export default function Candidate({ id }) {
  const [candidate, setCandidate] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [pasted, setPasted] = useState('')

  const load = () => api.getCandidate(id).then(setCandidate)

  useEffect(() => {
    load().catch((problem) => setError(problem.message))
  }, [id])

  // While the check is waiting or running, look again every couple of seconds.
  const pending = candidate?.status === 'waiting' || candidate?.status === 'in progress'
  useEffect(() => {
    if (!pending) return
    const timer = setTimeout(() => load().catch((problem) => setError(problem.message)), 2000)
    return () => clearTimeout(timer)
  }, [candidate])

  async function act(action) {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (problem) {
      setError(problem.message)
    }
    await load().catch((problem) => setError(problem.message))
    setBusy(false)
  }

  const retry = () => act(() => api.retryCheck(id))
  const paste = (event) => {
    event.preventDefault()
    act(() => api.pasteText(id, pasted))
  }

  if (!candidate) return error ? <p role="alert">{error}</p> : <p>Loading…</p>

  const { status, version, latest_version: latest } = candidate

  return (
    <>
      <p><a href={`/jobs/${candidate.job_id}`}>← {candidate.job_title}</a></p>
      <h1>{candidate.name || candidate.file_name}</h1>
      <p className="hint">
        {candidate.file_name} · rules version {version}
        {candidate.pasted_by && ` · text pasted by ${candidate.pasted_by}, not read from the file`}
        {candidate.applied_contact && ` · applied through the link · contact: ${candidate.applied_contact}`}
      </p>
      {latest > version && <p className="warning">The rules are now version {latest}. This result is for version {version}.</p>}
      {error && <p role="alert">{error}</p>}

      {status === 'needs text' && (
        <div className="warning">
          <p><strong>This CV could not be read, so there is no result.</strong> It has not been judged.</p>
          <p>{candidate.error}</p>
          <form onSubmit={paste}>
            <label>
              Paste the text of the CV
              <textarea rows="10" value={pasted} onChange={(e) => setPasted(e.target.value)} />
            </label>
            <button disabled={busy}>Check this text</button>
          </form>
        </div>
      )}

      {status === 'failed' && (
        <div className="warning">
          <p><strong>The check did not finish.</strong> This is not a judgement on the candidate.</p>
          <p>{candidate.error}</p>
          <button onClick={retry} disabled={busy}>Try again</button>
        </div>
      )}

      {pending && <p className="next">{status === 'waiting' ? 'This CV is waiting to be checked.' : 'This CV is being checked.'} The page updates by itself.</p>}

      {status === 'done' && (
        <>
          {candidate.warnings.map((warning) => <p className="warning" key={warning}>{warning}</p>)}
          <table>
            <thead>
              <tr><th>Rule</th><th>Result and reason</th><th>Their words</th></tr>
            </thead>
            <tbody>
              {candidate.results.map((result, index) => (
                <tr key={result.rule_id ?? index}>
                  <td>
                    {result.rule}
                    <div className="hint">{result.kind === 'must' ? 'Must have' : 'Good to have'}</div>
                  </td>
                  <td>
                    <span className={`outcome ${result.outcome.replace(' ', '-')}`}>{OUTCOMES[result.outcome]}</span>
                    <div>{result.reason}</div>
                    {result.flag && <div className="flag">⚠ {result.flag}</div>}
                    {result.kept_from && <div className="hint">Kept from the check for rules version {result.kept_from}: the rule did not change.</div>}
                    {result.conflict && (
                      <Settle onSave={async (outcome, reason) => {
                        await api.resolve(id, result.rule_id, outcome, reason, candidate.seen)
                        await load()
                      }} />
                    )}
                  </td>
                  <td>
                    {result.conflict ? (
                      ['cv', 'chat'].map((source) => (
                        <p key={source}>
                          <strong>{SOURCES[source]}: {OUTCOMES[result[source].outcome]}</strong><br />
                          <Line quote={result[source].quote} />
                        </p>
                      ))
                    ) : (
                      <>
                        <div className="hint">{SOURCES[result.source ?? 'cv']}</div>
                        <Line quote={result.quote} />
                        {result.differs && (
                          <p className="hint">
                            Details differ a little in the chat. {result.chat.quote ? <q>{result.chat.quote}</q> : result.chat.reason}
                          </p>
                        )}
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {candidate.to_ask?.length > 0 && (
            <>
              <h2>To be asked in the interview</h2>
              <ul>
                {candidate.to_ask.map((item) => (
                  <li key={item.rule}><span>{item.rule}</span> <span className="hint">{item.question}</span></li>
                ))}
              </ul>
            </>
          )}
          <p className="next">
            Every line shown is really in the CV or the chat. Whether it proves the rule is for you to judge.
          </p>
        </>
      )}

      {status === 'done' && (
        <Interview chat={candidate.chat} sample={candidate.is_sample} busy={busy}
          onInvite={() => act(() => api.invite(id))} onAssess={() => act(() => api.assessChat(id))} />
      )}

      <Decision decisions={candidate.decisions} latest={latest}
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

      {candidate.hidden_text && (
        <details>
          <summary>What the AI saw</summary>
          <p className="hint">Personal details are replaced by markers such as [NAME_1]. Check that nothing was missed.</p>
          <p className="pasted box">{candidate.hidden_text}</p>
        </details>
      )}
    </>
  )
}
