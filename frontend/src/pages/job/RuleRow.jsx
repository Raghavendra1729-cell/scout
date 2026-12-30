import { useEffect, useRef } from 'react'

const KINDS = [['must', 'Must'], ['good', 'Good']]

/** One rule on one line: must or good, and its words. Open, it shows the boxes to change it. */
export default function RuleRow({ number, rule, open, why, onOpen, onChange, onRemove }) {
  const words = useRef(null)
  useEffect(() => { if (open) words.current?.focus() }, [open])

  return (
    <li className={open ? 'open' : undefined}>
      <div className="rule-row">
        <span className="number">{number}</span>
        <div className="switch" role="group" aria-label={`Type of rule ${number}`}>
          {KINDS.map(([kind, title]) => (
            <button type="button" key={kind} aria-pressed={rule.kind === kind} onClick={() => onChange({ kind })}>{title}</button>
          ))}
        </div>
        <button type="button" className="rule-words" aria-expanded={open} aria-label={`Edit rule ${number}: ${rule.text || 'empty'}`} onClick={onOpen}>
          <span>{rule.text || 'New rule'}{rule.ask && <span className="hint"> Asked in the chat</span>}</span>
          <span className="edit" aria-hidden="true">{open ? 'Close' : 'Edit'}</span>
        </button>
      </div>
      {why && <p role="alert">{why}</p>}
      {open && (
        <div className="rule-boxes">
          <label>
            Rule
            <input ref={words} aria-label={`Rule ${number}`} placeholder="Something the person has done or holds" value={rule.text} maxLength={500}
              onChange={(e) => onChange({ text: e.target.value })} />
          </label>
          <label>
            Interview question
            <input aria-label={`Interview question for rule ${number}`} placeholder="Asked in the same words to every candidate"
              value={rule.question ?? ''} maxLength={500} onChange={(e) => onChange({ question: e.target.value })} />
          </label>
          <div className="rule-foot">
            <label className="choice">
              <input type="checkbox" checked={!!rule.ask} aria-label={`Ask rule ${number} in the chat, do not check the CV`}
                onChange={(e) => onChange({ ask: e.target.checked })} />
              Ask in the chat, do not check the CV
            </label>
            <button type="button" className="plain" aria-label={`Remove rule ${number}`} onClick={onRemove}>Remove</button>
          </div>
        </div>
      )}
    </li>
  )
}
