import { useState } from 'react'
import * as api from '../../api.js'
import { AdvertText, Button, Copy, Problem } from '../../ui.jsx'

/** The advert as applicants will see it, and beside it the link and the message to send around. */
export default function Advert({ id, job, latest, reload }) {
  const [words, setWords] = useState(null) // what is being edited, or null
  const [error, setError] = useState('')
  const [refused, setRefused] = useState([])
  const [busy, setBusy] = useState('')
  const { advert } = job
  const link = advert && window.location.origin + advert.apply_path
  const outreach = advert && `${advert.outreach}\n\nApply here: ${link}`

  async function act(name, action) {
    setBusy(name)
    setError('')
    setRefused([])
    try {
      await action()
    } catch (problem) {
      setError(problem.message)
      setRefused(problem.refused ?? [])
    }
    setBusy('')
  }
  const draft = () => act('draft', async () => setWords(await api.draftAdvert(id)))
  const approve = (event) => {
    event.preventDefault()
    act('approve', async () => {
      await api.approveAdvert(id, words)
      await reload()
      setWords(null)
    })
  }
  const close = () => act('close', async () => {
    await api.closeJob(id, !job.closed)
    await reload()
  })
  const wrong = (
    <>
      <Problem>{error}</Problem>
      {refused.length > 0 && <ul className="note">{refused.map((item) => <li key={item.text}><q>{item.text}</q> {item.why}</li>)}</ul>}
    </>
  )

  if (words) {
    return (
      <form className="advert-edit" onSubmit={approve}>
        <div className="job-columns">
          <label>Job advert<textarea rows="16" value={words.advert} onChange={(e) => setWords({ ...words, advert: e.target.value })} /></label>
          <label>Message to send to people<textarea rows="7" value={words.outreach} onChange={(e) => setWords({ ...words, outreach: e.target.value })} /></label>
        </div>
        {wrong}
        <div className="buttons">
          <Button busy={busy === 'approve'} working="Checking the words…">Approve these words</Button>
          <button type="button" className="quiet" disabled={!!busy} onClick={() => setWords(null)}>Cancel</button>
        </div>
      </form>
    )
  }
  if (!advert) {
    return (
      <div className="empty">
        <p>Scout writes the advert from the approved rules. Nothing is public until you approve it. Then you get a link where people apply.</p>
        {wrong}
        <Button type="button" busy={busy === 'draft'} working="Writing…" onClick={draft}>Draft the advert</Button>
      </div>
    )
  }
  return (
    <div className="job-columns">
      <div className="paper">
        <h2 className="advert-title">{job.title}</h2>
        <AdvertText text={advert.advert} />
      </div>
      <aside className="advert-side">
        {job.closed && <p className="note">This job is closed: the apply link takes no applications.</p>}
        {advert.rules_version < latest && <p className="note">Written from rules version {advert.rules_version}, now version {latest}. Press Draft again to update it.</p>}
        <section>
          <h3>Apply link</h3>
          <p className="link-text"><a href={advert.apply_path} target="_blank" rel="noreferrer">{link}</a></p>
          <Copy text={link}>Copy apply link</Copy>
        </section>
        <section>
          <h3>Message to send to people</h3>
          <p className="pasted">{outreach}</p>
          <Copy text={outreach}>Copy message</Copy>
        </section>
        <section>
          <h3>Change it</h3>
          <p className="hint">Approved by {advert.approved_by}.</p>
          <div className="buttons">
            <button type="button" className="quiet" disabled={!!busy} onClick={() => setWords({ advert: advert.advert, outreach: advert.outreach })}>Edit</button>
            <Button type="button" className="quiet" busy={busy === 'draft'} working="Writing…" disabled={!!busy} onClick={draft}>Draft again</Button>
            <Button type="button" className="quiet" busy={busy === 'close'} disabled={!!busy} onClick={close}>{job.closed ? 'Reopen this job' : 'Close this job'}</Button>
          </div>
          {wrong}
        </section>
      </aside>
    </div>
  )
}
