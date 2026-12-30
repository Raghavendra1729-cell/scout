import { useState } from 'react'
import { GROUPS, SUGGESTED, Tally } from '../../ui.jsx'
import { nextStep } from '../candidate/steps.js'
import AddCvs from './AddCvs.jsx'

const NOT_DONE = {
  'needs text': 'Could not be read. Not judged.', failed: 'Check failed. Not judged.',
  waiting: 'Waiting to be checked', 'in progress': 'Being checked…',
}
const PEN = { met: 'met', check: 'unclear', not_met: 'not-met' }

function Found({ person, latest }) {
  if (person.status !== 'done') return <span className="hint">{NOT_DONE[person.status]}</span>
  const counts = [['met', person.met], ['not met', person.not_met], ['unclear', person.unclear]].filter(([, count]) => count)
  const { now, could_reach: reach } = person.score ?? {}
  return (
    <>
      {person.score && <span className="person-score"><strong>{now}</strong> of 100{reach > now && <span className="hint"> could reach {reach}</span>}</span>}
      {person.suggestion && !person.decision && <span className="person-suggested">After the chat: <strong className={`pen ${SUGGESTED[person.suggestion.choice][1]}`}>{SUGGESTED[person.suggestion.choice][0]}</strong></span>}
      {person.tricked && <span className="hint"><strong>Look first:</strong> it holds instructions aimed at an AI</span>}
      <Tally outcomes={counts.flatMap(([outcome, count]) => Array(count).fill(outcome))} />
      <span>{counts.map(([outcome, count]) => `${count} ${outcome}`).join(', ') || 'No must-have is checked in the CV'}</span>
      {person.good_total > 0 && <span className="hint">{person.good_met} of {person.good_total} good-to-haves</span>}
      {person.version < latest && <span className="hint">For rules version {person.version}, now version {latest}</span>}
    </>
  )
}

function Person({ person, latest }) {
  const href = `/candidates/${person.id}`
  const step = nextStep(person) // the same words as the button on the person's own page
  return (
    <li>
      <a className="person-name" href={href}>{person.name || person.file_name}</a>
      <div className="person-found"><Found person={person} latest={latest} /></div>
      <div className="person-next">
        {person.decision && <strong>Decided {person.decision}</strong>}
        {step && (step.text ? <span className="hint">{step.text}</span> : <a className="button quiet" href={href}>{step.label}</a>)}
      </div>
    </li>
  )
}

function progressWords({ total, checked, pending, needs_text: unread, failed }) {
  const parts = [`${checked} of ${total} checked.`]
  if (pending) parts.push(`${pending} still to do.`)
  if (unread) parts.push(`${unread} could not be read.`)
  if (failed) parts.push(`${failed} failed.`)
  return parts.join(' ')
}

/** Everyone in this job, one row each. The filter shows one group at a time. */
export default function Candidates({ id, listing, latest, reload, onAdvert }) {
  const [group, setGroup] = useState('all')
  const [adding, setAdding] = useState(false)
  if (!listing) return <p>Loading…</p>

  const { candidates: people, progress } = listing
  const inGroup = (key) => people.filter((person) => key === 'all' || (person.group ?? 'none') === key)
  const filters = [['all', 'Everyone'], ...Object.entries(GROUPS), ['none', 'Not judged']]
    .filter(([key]) => key !== 'none' || group === 'none' || inGroup('none').length)
  const shown = inGroup(group)
  const empty = people.length === 0

  // The drop area closes by itself, unless it has to say that a file was not added.
  async function added(someRefused) {
    setAdding(true) // open until the list is new, so that an error still has a place to show
    try {
      await reload()
    } catch {
      throw new Error('The upload is done, but the list did not update. Reload the page to see it.')
    }
    setAdding(someRefused)
  }

  return (
    <>
      <div className="toolbar">
        {!empty && (
          <div className="filters" role="group" aria-label="Show">
            {filters.map(([key, title]) => (
              <button type="button" key={key} aria-pressed={group === key} onClick={() => setGroup(key)}>
                {PEN[key] && <span className={`pen ${PEN[key]}`} aria-hidden="true" />}
                {title} <span className="count-of">{inGroup(key).length}</span>
              </button>
            ))}
          </div>
        )}
        {!empty && !adding && <button type="button" onClick={() => setAdding(true)}>Add CVs</button>}
      </div>
      {(adding || empty) && <AddCvs id={id} onAdded={added} onClose={empty ? null : () => setAdding(false)} />}
      {empty && <p>Or let people apply by themselves: <button type="button" className="plain" onClick={onAdvert}>write the advert and get an apply link</button>.</p>}
      {progress?.total > 0 && (
        <div className="progress">
          {progress.pending > 0 && <progress aria-label="CVs checked" max={progress.total} value={progress.total - progress.pending} />}
          <p role="status" className="hint">{progressWords(progress)}</p>
        </div>
      )}
      {!empty && (shown.length ? (
        <ul className="people">{shown.map((person) => <Person key={person.id} person={person} latest={latest} />)}</ul>
      ) : <p className="empty">Nobody in this group.</p>)}
    </>
  )
}
