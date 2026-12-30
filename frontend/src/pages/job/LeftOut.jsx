import { useMedia } from '../../useMedia.js'

/** Every line of the job description that became no rule, and why. The manager can put one back while editing. */
function Lines({ items, button, onAdd }) {
  return (
    <ul>
      {items.map((item, i) => (
        <li key={i}>
          <q>{item.text}</q>
          <p>{item.why}</p>
          {onAdd && <button type="button" className="plain" aria-label={`${button}: ${item.text}`} onClick={() => onAdd(item)}>{button}</button>}
        </li>
      ))}
    </ul>
  )
}

export default function LeftOut({ refused = [], leftOut = [], onAdd }) {
  const phone = useMedia('(max-width: 60rem)') // there the rules are below, so the longer list starts folded
  return (
    <>
      {refused.length > 0 && (
        <section className="left-out refused">
          <h3>Refused as unfair</h3>
          <Lines items={refused} button="Write a fair rule instead" onAdd={onAdd && (() => onAdd(''))} />
        </section>
      )}
      {leftOut.length > 0 && (
        <details className="left-out" open={!phone}>
          <summary>{leftOut.length} {leftOut.length === 1 ? 'line' : 'lines'} left out of the rules, and why</summary>
          <Lines items={leftOut} button="Add as a rule" onAdd={onAdd && ((item) => onAdd(item.text))} />
        </details>
      )}
      {onAdd && refused.length + leftOut.length > 0 && <p className="hint">A line you add is checked for fairness again when you approve.</p>}
    </>
  )
}
