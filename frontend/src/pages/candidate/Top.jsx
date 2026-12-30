import { Action } from '../../ui.jsx'
import { canInvite, nextStep, track, verdict } from './steps.js'

function Track({ candidate, phone }) {
  return (
    <ol className="track" aria-label="Where this person is">
      {track(candidate).map((step) => (
        <li key={step.title} className={step.state} aria-current={step.state === 'now' ? 'step' : undefined}>
          <svg viewBox="0 0 20 20" aria-hidden="true">{step.state === 'done' ? <path d="M3 11.5 L8 16 L17.5 3.5" /> : <circle cx="10" cy="10" r="6" />}</svg>
          {phone ? step.title : step.text}
        </li>
      ))}
    </ol>
  )
}

/** Previous and next person in this job, in the order of the job's list. */
function Neighbours({ people, id }) {
  const at = people.findIndex((person) => person.id === id)
  if (at < 0 || people.length < 2) return null
  const to = (person, label) => (person
    ? <a href={`/candidates/${person.id}`} aria-label={`${label}: ${person.name || person.file_name}`}>{label}</a>
    : <span className="off">{label}</span>)
  return <nav className="neighbours" aria-label="Candidates">{to(people[at - 1], 'Previous')}<span>{at + 1} of {people.length}</span>{to(people[at + 1], 'Next')}</nav>
}

/** The one main button. When its place is already open it steps back, so only one button on the page asks for attention. */
function Next({ candidate, place, actions, onPlace }) {
  const step = nextStep(candidate)
  if (!step) return null
  if (step.text) return <p className="next-text">{step.text}</p>
  if (step.run) return <Action working={step.working} run={actions[step.run]}>{step.label}</Action>
  if (step.place === place) return <p className="next-text">Next: {step.label[0].toLowerCase() + step.label.slice(1)}</p>
  return <button type="button" onClick={() => onPlace(step.place)}>{step.label}</button>
}

/** Scout does not answer the candidate's own questions, so the hiring team must not miss them. */
function Asked({ candidate }) {
  const { asked = [], name, applied_contact: contact } = candidate
  if (!asked.length) return null
  return (
    <div className="note asked">
      <strong>{name || 'The candidate'} asked in the chat:</strong>
      <ul>{asked.map((words) => <li key={words}><q>{words}</q></li>)}</ul>
      <span>Scout did not answer. Please reply yourself{contact && `: ${contact}`}. Nothing they asked counts for or against them.</span>
    </div>
  )
}

export default function Top({ candidate, people, place, phone, actions, onPlace, onAsk }) {
  const result = candidate.group && verdict(candidate)
  const [decision] = candidate.decisions ?? []
  const left = candidate.to_ask?.length ?? 0
  return (
    <header className="top">
      <div className="crumbs">
        <a href={`/jobs/${candidate.job_id}`}>{candidate.job_title}{candidate.is_sample && ' (sample)'}</a>
        <Neighbours people={people} id={candidate.id} />
      </div>
      <div className="who">
        <div>
          <h1>{candidate.name || candidate.file_name}</h1>
          {result && (
            <div className="result">
              {result.parts.map((part) => <strong key={part.text} className={`pen ${part.outcome}`}>{part.text}</strong>)}
              {result.rest && <span>{result.rest}</span>}
              {left > 0 && !decision && <span>{left} more to ask in the chat</span>}
            </div>
          )}
        </div>
        <div className="next">
          {canInvite(candidate) && nextStep(candidate)?.run !== 'invite' && (
            <Action className="quiet" working="Making the link…" run={actions.invite}>Invite to chat</Action>
          )}
          <Next candidate={candidate} place={place} actions={actions} onPlace={onPlace} />
        </div>
      </div>
      <div className="track-row">
        <Track candidate={candidate} phone={phone} />
        <button type="button" className="plain" onClick={onAsk}>Ask why</button>
      </div>
      <Asked candidate={candidate} />
      {(candidate.warnings ?? []).map((warning) => <p className="note" key={warning}>{warning}</p>)}
      {candidate.latest_version > candidate.version && (
        <p className="note">The rules are now version {candidate.latest_version}. This result is for version {candidate.version}.</p>
      )}
      {decision?.choice === 'yes' && candidate.results?.some((r) => r.kind === 'must' && r.outcome === 'not met') && (
        <p className="note"><strong>The decision is yes, and a must-have is not met.</strong> Look at it again before you send an offer.</p>
      )}
      {decision && candidate.latest_version > decision.version && (
        <p className="note">The decision was made on rules version {decision.version}. The rules have changed since.</p>
      )}
    </header>
  )
}
