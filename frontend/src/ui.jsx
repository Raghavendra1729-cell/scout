// The few pieces every page shares.
import { useState } from 'react'

export const OUTCOMES = { met: 'Met', 'not met': 'Not met', unclear: 'Unclear' }
export const GROUPS = { met: 'Must-haves met so far', check: 'Needs checking', not_met: 'A must-have not met' }
export const SUGGESTED = { offer: ['Go ahead to an offer', 'met'], check: ['Check first', 'unclear'], no: ['Do not go ahead', 'not-met'] }
/** The CSS class for a result: 'not met' becomes not-met. */
export const css = (outcome) => outcome.replace(' ', '-')
const cap = (text) => text && text[0].toUpperCase() + text.slice(1)
export const when = (time) => new Date(time).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })

/** A button that shows when it is working. */
export function Button({ busy, working = 'Working…', children, disabled, ...props }) {
  return (
    <button {...props} disabled={busy || disabled}>
      {busy && <span className="spin" aria-hidden="true" />}
      {busy ? working : children}
    </button>
  )
}

export const Problem = ({ children }) => (children ? <p role="alert">{children}</p> : null)

/** A button for one thing done on the server: it shows that it is working, and any problem right below it. */
export function Action({ run, working, children, ...props }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function click() {
    setBusy(true)
    setError('')
    try {
      await run()
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  return (
    <div className="action">
      <Button type="button" {...props} busy={busy} working={working} onClick={click}>{children}</Button>
      <Problem>{error}</Problem>
    </div>
  )
}

export function Copy({ text, children = 'Copy' }) {
  const [said, setSaid] = useState('')

  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setSaid('Copied.')
    } catch {
      setSaid('Could not copy. Select the text and copy it yourself.')
    }
  }

  return (
    <div className="action">
      <button type="button" className="quiet" onClick={copy}>{children}</button>
      {said && <span role="status">{said}</span>}
    </div>
  )
}

/** One small stroke of highlighter per rule. The words are always next to it. */
export function Tally({ outcomes }) {
  return (
    <span className="tally" aria-hidden="true">
      {outcomes.map((outcome, index) => <span key={index} className={`pen ${css(outcome)}`} />)}
    </span>
  )
}

const size = (file) => (file.size > 1e6 ? `${(file.size / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(file.size / 1000))} KB`)

/** A place to drop files on, or to press and choose them. */
export function FileDrop({ label, hint, multiple = false, files, onFiles }) {
  const [over, setOver] = useState(false)
  const take = (list) => { if (list.length) onFiles(multiple ? [...list] : [list[0]]) }
  // The browser says nothing when the same file is chosen twice, so the input is emptied before each choice.
  return (
    <label className={over ? 'file-drop over' : 'file-drop'}
      onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files) }}>
      <input type="file" className="unseen" aria-label={label} multiple={multiple} accept=".pdf,.docx,.txt" onChange={(e) => take(e.target.files)}
        onClick={(e) => { e.target.value = '' }} />
      {files.length === 0 ? <strong>{label}</strong> : (
        <ul>{files.slice(0, 6).map((file) => <li key={file.name}><strong>{file.name}</strong> <span className="hint">{size(file)}</span></li>)}</ul>
      )}
      {files.length > 6 && <span>and {files.length - 6} more</span>}
      <span className="hint">{files.length ? 'Press or drop to choose again.' : hint}</span>
    </label>
  )
}

const HEADING = /^(what you need|you need|nice to have|what you will do|about the job|how to apply)\s*:\s*/i

/** Advert text as a page: "What you need:" becomes a heading and lines with a dash become a list. */
export function AdvertText({ text }) {
  const blocks = []
  for (const line of text.split('\n').map((words) => words.trim()).filter(Boolean)) {
    const heading = line.match(HEADING)
    const rest = heading ? line.slice(heading[0].length) : line
    if (heading) blocks.push({ heading: heading[1] })
    if (/^[-*•]\s*/.test(rest)) {
      if (!blocks.at(-1)?.items) blocks.push({ items: [] })
      blocks.at(-1).items.push(cap(rest.replace(/^[-*•]\s*/, '')))
    } else if (rest) blocks.push({ words: cap(rest) })
  }
  return (
    <div className="advert-text">
      {blocks.map((block, i) => (block.heading ? <h2 key={i}>{block.heading}</h2>
        : block.items ? <ul key={i}>{block.items.map((item) => <li key={item}>{item}</li>)}</ul> : <p key={i}>{block.words}</p>))}
    </div>
  )
}
