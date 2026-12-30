import { OUTCOMES } from '../../ui.jsx'

// Contact details and the like stay hidden on this page: they show as a bar of ink, saying what is under it.
const HIDDEN = /\[(EMAIL|LINK|PHONE|ADDRESS|BIRTH|GENDER|NAME|TITLE|PRONOUN)_\d+\]/
const WORDS = { birth: 'age' }
const word = (kind) => WORDS[kind.toLowerCase()] ?? kind.toLowerCase()

export const Redacted = ({ text }) =>
  text.split(HIDDEN).map((part, i) => (i % 2 ? <span className="ink-bar" key={i}>{word(part)} hidden</span> : part))

/** The pieces of one line. A piece that proves something is highlighted, and clicking it opens its rule. */
export function Marked({ pieces, active, stroke, onPick }) {
  return pieces.map((piece, i) => {
    if (!piece.on.length) return <Redacted text={piece.text} key={i} />
    const rules = piece.on.map((mark) => mark.rule)
    const shown = piece.on.find((mark) => mark.rule === active) ?? piece.on[0]
    const drawing = stroke?.rule === shown.rule && active === shown.rule
    // A line can prove several rules: clicking again opens the next of them.
    const next = rules[(rules.indexOf(active) + 1) % rules.length]
    return (
      <mark
        key={drawing ? `${i} ${stroke.count}` : i} // a new key starts the drawing again
        className={`${shown.outcome.replace(' ', '-')}${shown.rule === active ? ' active' : ''}${drawing ? ' drawing' : ''}`}
        style={drawing ? { '--order': piece.order[shown.rule] } : undefined}
        data-rules={rules.join(' ')}
        onClick={() => onPick(next)}
      >
        <Redacted text={piece.text} />
      </mark>
    )
  })
}

/** The pen notes in the margin: which rules a line is about, and the result in words. Also the way in by keyboard. */
export function Notes({ marks, active, onPick }) {
  return (
    <span className="margin">
      {marks.map((mark, i) => {
        const next = marks[i + 1] // rules side by side with the same result say it once
        const same = next && next.outcome === mark.outcome && next.settled === mark.settled
        return (
        <button type="button" key={mark.rule} className={mark.rule === active ? 'margin-note active' : 'margin-note'}
          aria-label={`Rule ${mark.rule + 1}: ${OUTCOMES[mark.outcome]}${mark.settled ? ', settled by the manager' : ''}. Open it.`} onClick={() => onPick(mark.rule)}>
          {mark.rule + 1}{!same && ` ${OUTCOMES[mark.outcome]}${mark.settled ? ', settled' : ''}`}
        </button>
        )
      })}
    </span>
  )
}
