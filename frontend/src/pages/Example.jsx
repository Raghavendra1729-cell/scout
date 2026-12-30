// A small made-up CV, marked the way Scout marks a real one. Only for the first page.
const LINES = [
  { text: 'Leela Rao', look: 'cv-name' },
  { bar: 'email hidden' },
  { text: 'Work experience', look: 'cv-heading' },
  { text: 'Shift lead, Corner Cafe, 2022 to present', pen: 'met', rule: 'Cafe work', word: 'Met' },
  { text: 'Runs the evening shift with a team of four', pen: 'met', rule: 'Led a team', word: 'Met' },
  { text: 'Certificates', look: 'cv-heading' },
  { text: 'First aid, 2025', pen: 'unclear', rule: 'Food hygiene', word: 'Unclear, Scout asks' },
  { text: 'Availability', look: 'cv-heading' },
  { text: 'Weekday mornings only', pen: 'not-met', rule: 'Weekends', word: 'Not met' },
]

export default function Example() {
  const marked = LINES.filter((line) => line.pen)
  return (
    <figure className="example">
      <div className="paper">
        {LINES.map((line, i) => (
          <div className={`example-line ${line.look ?? ''}`} key={i}>
            <span>
              {line.bar ? <span className="ink-bar">{line.bar}</span>
                : line.pen ? <mark className={`${line.pen} drawing`} style={{ '--order': marked.indexOf(line) + 1 }}>{line.text}</mark> : line.text}
            </span>
            {line.pen && <span className="example-note"><strong>{line.rule}</strong> {line.word}</span>}
          </div>
        ))}
      </div>
      <figcaption>A made-up CV, marked by Scout</figcaption>
    </figure>
  )
}
