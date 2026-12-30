import { useEffect, useMemo, useRef, useState } from 'react'
import { Marked, Notes } from './Marked.jsx'
import { cut, marksIn } from './marks.js'

const HEADING = /^(personal )?(profile|summary|objective|about me|(work |professional )?experience|employment( history)?|education|qualifications|certificat(es|ions)|skills|languages|availability|projects|interests|references|other)\s*:?$/i

// Plain text has lost its layout. This gives back the little that is certain: the name, headings and lists.
function look(line, first, name) {
  if (first && name && line.trim().toLowerCase() === name.toLowerCase()) return 'cv-name'
  if (HEADING.test(line.trim())) return 'cv-heading'
  if (/^\s*[-•*]\s/.test(line)) return 'cv-item'
  return line.trim() ? '' : 'cv-gap'
}

/** The CV as a sheet of paper with its proof lines marked. */
export default function Cv({ candidate, active, stroke, onPick }) {
  const [asAi, setAsAi] = useState(false)
  const paper = useRef(null)
  const text = (asAi ? candidate.hidden_text : candidate.cv_text) ?? ''
  const lines = useMemo(() => cut(text, marksIn(text, candidate.results, 'cv')), [text, candidate.results])
  const first = lines.findIndex(({ line }) => line.trim())

  useEffect(() => {
    if (!stroke) return
    paper.current?.querySelector(`mark[data-rules~="${stroke.rule}"]`)?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
  }, [stroke])

  return (
    <>
      <div className="paper cv" ref={paper}>
        {lines.map(({ line, pieces, starts }, i) => (
          <div className={`cv-line ${look(line, i === first, candidate.name)}`} key={i}>
            <span className="cv-words"><Marked pieces={pieces} active={active} stroke={stroke} onPick={onPick} /></span>
            {starts.length > 0 && <Notes marks={starts} active={active} onPick={onPick} />}
          </div>
        ))}
      </div>
      <p className="paper-foot hint">
        <span>
          {asAi ? 'This is what the AI step that judges was given. Code took out contact details first. Then one AI step read the CV, only to find the name, address, age and gender, so they could be hidden too.'
            : `The text of ${candidate.file_name}${candidate.pasted_by ? `, pasted by ${candidate.pasted_by}` : ''}. Personal details are hidden on this page.`}
        </span>
        <button type="button" className="plain" onClick={() => setAsAi(!asAi)}>{asAi ? 'Show the CV' : 'Show what the AI saw'}</button>
      </p>
    </>
  )
}
