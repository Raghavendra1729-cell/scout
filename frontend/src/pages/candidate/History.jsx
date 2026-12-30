import { css, OUTCOMES, SUGGESTED } from '../../ui.jsx'
import { Redacted } from './Marked.jsx'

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
  decided: (e) => `decided ${e.choice}${e.version ? `, on rules version ${e.version}` : ''}`,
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
  'asked about a person': () => 'wrote that they may want a person, and was shown the button',
  'asked for a person': () => 'asked for a person instead of the chat',
  'chat assessed': () => 'read the chat answers',
  'conflict settled': () => 'settled a difference between the CV and the chat',
  'reason warned': () => 'warned that a decision reason may be unfair',
}
const day = (at) => new Date(at).toLocaleDateString([], { day: 'numeric', month: 'long', year: 'numeric' })
const time = (at) => new Date(at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })

function Found({ results }) {
  return (
    <details>
      <summary>What was found</summary>
      <ul>
        {results.map((r) => (
          <li key={r.rule}>
            <span className={`pen ${css(r.outcome)}`}>{OUTCOMES[r.outcome]}</span> {r.rule}. <Redacted text={r.reason} /> {r.quote && <q><Redacted text={r.quote} /></q>} {r.flag && <Redacted text={r.flag} />}
          </li>
        ))}
      </ul>
    </details>
  )
}

/** Who did what, when and why. Oldest first, one heading per day. */
export default function History({ entries = [] }) {
  return (
    <div className="paper">
      <h2>Who did what, and when</h2>
      <ol aria-label="History" className="history">
        {entries.map((entry, i) => (
          <li key={i}>
            {(i === 0 || day(entries[i - 1].at) !== day(entry.at)) && <h3>{day(entry.at)}</h3>}
            <time dateTime={entry.at}>{time(entry.at)}</time>
            <div>
              <strong>{entry.actor}</strong> {(WHAT[entry.action] ?? (() => entry.action))(entry)}
              {entry.question && <p><q>{entry.question}</q></p>}
              {entry.answer && <p>Answer given: {entry.answer}</p>}
              {entry.why && <p>{entry.why}</p>}
              {entry.score != null && <p className="hint">Match score then: {entry.score} of 100.{entry.suggested && ` Scout suggested: ${SUGGESTED[entry.suggested][0].toLowerCase()}.`}</p>}
              {entry.model && <p className="hint">AI model: {entry.model}</p>}
              {entry.results && <Found results={entry.results} />}
            </div>
          </li>
        ))}
      </ol>
    </div>
  )
}
