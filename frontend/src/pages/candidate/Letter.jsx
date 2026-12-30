import { useEffect, useState } from 'react'
import * as api from '../../api.js'
import { Button, Copy, Problem } from '../../ui.jsx'

const TERMS = [['company', 'Company name'], ['salary', 'Salary'], ['start_date', 'Start date'], ['terms', 'Other terms']]
const NAMES = { offer: 'offer', rejection: 'rejection' }

/** Drafted by Scout from the decision, then edited, approved and sent by a person. */
export default function Letter({ candidate, reload }) {
  const { id, letter } = candidate
  const [decision] = candidate.decisions ?? []
  const [terms, setTerms] = useState({ company: '', salary: '', start_date: '', terms: '' })
  const [text, setText] = useState(letter?.text ?? '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')

  useEffect(() => setText(letter?.text ?? ''), [letter?.id, letter?.text])

  if (!decision) {
    return (
      <div className="paper">
        <h2>No letter yet</h2>
        <p>Decide first. A yes drafts an offer, a no drafts a rejection. You read and approve it, and send it yourself.</p>
      </div>
    )
  }

  const kind = decision.choice === 'yes' ? 'offer' : 'rejection'
  const current = letter && !letter.out_of_date && letter.kind === kind ? letter : null

  async function act(name, action) {
    setBusy(name)
    setError('')
    try {
      await action()
      await reload()
    } catch (problem) {
      setError(problem.message)
    }
    setBusy('')
  }

  // What is on screen is saved first, so what is approved is what the manager sees.
  const approve = () => act('approve', async () => {
    if (text !== letter.text) await api.editLetter(letter.id, text)
    await api.approveLetter(letter.id, text)
  })

  const draft = (
    <form onSubmit={(e) => { e.preventDefault(); act('draft', () => api.draftLetter(id, terms)) }}>
      {kind === 'offer' && (
        <>
          <p className="hint">Anything you leave empty shows as a blank, to fill in or delete before you approve.</p>
          <div className="terms">
            {TERMS.map(([key, label]) => (
              <label key={key}>{label}<input value={terms[key]} onChange={(e) => setTerms({ ...terms, [key]: e.target.value })} /></label>
            ))}
          </div>
        </>
      )}
      <Button className={current ? 'quiet' : undefined} busy={busy === 'draft'} working="Drafting…">Draft the {NAMES[kind]}</Button>
    </form>
  )

  const changed = current && text !== current.text
  return (
    <div className="paper letter">
      <h2>{kind === 'offer' ? 'Offer letter' : 'Rejection letter'}</h2>
      {letter && !current && (
        <p className="note">
          {letter.sent_by ? `An earlier ${NAMES[letter.kind]} was already marked as sent, before the decision changed.`
            : `The decision changed, so the earlier ${NAMES[letter.kind]} cannot be used.`}
        </p>
      )}
      {!current && draft}
      {current && (
        <>
          <textarea aria-label="Letter" value={text} readOnly={!!current.sent_by} onChange={(e) => setText(e.target.value)} />
          <p role="status">
            {current.sent_by ? `Marked as sent by ${current.sent_by}.`
              : !current.approved_by && text.includes('____') ? 'Fill in each blank or delete its line, then approve it. Scout does not send anything.'
                : !current.approved_by ? 'Read it and change what you like, then approve it. Scout does not send anything.'
                : changed ? 'You changed it after approving. Approve it again.'
                  : `Approved by ${current.approved_by}. Copy it into your own email, send it, then press I have sent it.`}
          </p>
          <Problem>{error}</Problem>
          {!current.sent_by && (
            <div className="buttons">
              {(!current.approved_by || changed) && (
                <Button type="button" busy={busy === 'approve'} working="Approving…" onClick={approve}>Approve the {NAMES[kind]}</Button>
              )}
              {current.approved_by && !changed && (
                <>
                  <Button type="button" busy={busy === 'sent'} working="Saving…" onClick={() => act('sent', () => api.letterSent(current.id))}>I have sent it</Button>
                  <Copy text={text}>Copy letter</Copy>
                </>
              )}
            </div>
          )}
          {current.sent_by && <details><summary>Write a new one</summary>{draft}</details>}
        </>
      )}
      {!current && <Problem>{error}</Problem>}
    </div>
  )
}
