import { useState } from 'react'
import { SUGGESTED } from '../../ui.jsx'
import { toCheck } from './steps.js'

/** The match score, how it moved after the chat, and what to look at before deciding. Code counts it, not the AI. */
export default function Score({ candidate, onOpen }) {
  const [how, setHow] = useState(false)
  const { score, suggestion, results = [], decisions = [] } = candidate
  if (!score) return null
  const { now, cv, could_reach: reach } = score
  const checks = toCheck(candidate)
  const talked = results.some((result) => result.chat) // also while a second chat is running
  const [suggested, pen] = SUGGESTED[suggestion?.choice] ?? []
  return (
    <section className="score" aria-label="Match score">
      {suggested && (
        <div className="suggested">
          <p>Scout suggests: <strong className={`pen ${pen}`}>{suggested}</strong></p>
          <p>{suggestion.why}</p>
        </div>
      )}
      <div className="score-top">
        <p className="score-number"><strong>{now}</strong> <span>of 100 match score</span></p>
        <button type="button" className="plain" aria-expanded={how} onClick={() => setHow(!how)}>How it is counted</button>
      </div>
      <div className="score-bar" aria-hidden="true">
        <span className="pen met" style={{ width: `${now}%` }} />
        <span className="pen unclear" style={{ width: `${reach - now}%` }} />
        <span className="pen not-met" style={{ width: `${100 - reach}%` }} />
      </div>
      <p>
        {talked ? `${cv} from the CV alone, ${now} after the chat.` : 'From the CV alone.'}
        {reach > now && ` Could reach ${reach} if what is still open turns out met.`}
      </p>
      {how && <p className="hint">Each must-have that is met counts 2 points, each good-to-have 1. Unclear, not asked and not met count 0. The suggestion follows from your rules too: if a must-have is not met, do not go ahead. If something is open, told differently or written to trick the AI, check first. Otherwise, an offer. The decision is yours.</p>}
      {checks.length > 0 && !decisions.length && (
        <div className="to-check">
          <h3>Look at this before you decide</h3>
          <ul>
            {checks.map(({ words, rules }) => (
              <li key={words}>
                {words}{' '}
                {rules.map((rule) => <button type="button" className="plain" key={rule} onClick={() => onOpen(rule)}>Rule {rule + 1}</button>)}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
