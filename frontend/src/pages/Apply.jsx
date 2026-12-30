import { useEffect, useState } from 'react'
import * as api from '../api.js'
import DemoNotice from '../DemoNotice.jsx'
import { AdvertText, Button, FileDrop, Problem } from '../ui.jsx'

/** What an applicant is told about the AI. It is what screen.py really does, in plain words. */
function HowItIsRead() {
  return (
    <div className="how-read">
      <h3>How your CV is read</h3>
      <ol className="plain-steps">
        <li>Code takes out your email, phone number and links.</li>
        <li>One AI step reads your CV only to find your name, address, age and gender, so they can be hidden too.</li>
        <li>Another AI step gets the CV without them, and compares it with what the job needs.</li>
      </ol>
      <p><strong>A person decides, not the AI.</strong> Your CV and details are saved for the hiring team.</p>
    </div>
  )
}

function Sent({ unreadable, onAgain }) {
  return (
    <div role="status">
      <h2>{unreadable ? 'We have your file, but could not read it' : 'Thank you, your application is in'}</h2>
      {unreadable ? (
        <p>We could not read the text in it. It may be a scan or a damaged file. If you have a PDF or Word file with real text, please send that. Otherwise the hiring team will ask you for another copy.</p>
      ) : <p>We have received your application. A person from the hiring team will be in touch. The next step may be a short chat with an AI, and a person always decides.</p>}
      {unreadable && <button type="button" onClick={onAgain}>Send another file</button>}
      <p>You can close this page.</p>
    </div>
  )
}

/** The public apply page. No login: the link is all that is needed. */
export default function Apply({ token }) {
  const [page, setPage] = useState(null)
  const [name, setName] = useState('')
  const [contact, setContact] = useState('')
  const [files, setFiles] = useState([])
  const [sent, setSent] = useState(null) // the answer to the application, once it is in
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.getApplyPage(token).then(setPage).catch((problem) => setError(problem.message))
  }, [token])

  async function send(event) {
    event.preventDefault()
    const missing = [!name.trim() && 'your name', !contact.trim() && 'an email or phone number', !files.length && 'your CV file'].filter(Boolean)
    if (missing.length) return setError(`Please add ${new Intl.ListFormat('en-GB').format(missing)}.`)
    setBusy(true)
    setError('')
    try {
      setSent(await api.sendApplication(token, name, contact, files[0]))
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  if (!page) return <main className="public-plain">{error ? <Problem>{error}</Problem> : <p>Loading…</p>}</main>

  return (
    <main className="apply">
      <header>
        <DemoNotice />
        <h1>{page.title}</h1>
        {page.open && !sent && <a className="button" href="#apply">Apply now</a>}
      </header>
      <div className="apply-columns">
        <section className="paper"><AdvertText text={page.advert} /></section>
        <section className="apply-form" id="apply">
          {!page.open ? <><h2>This job is closed</h2><p>It is no longer taking applications.</p></>
            : sent ? <Sent unreadable={sent.unreadable} onAgain={() => { setSent(null); setFiles([]) }} /> : (
              <form onSubmit={send} noValidate>
                <h2>Apply</h2>
                <label>Your name<input value={name} maxLength={80} autoComplete="name" onChange={(e) => setName(e.target.value)} /></label>
                <label>Email or phone<input value={contact} maxLength={200} onChange={(e) => setContact(e.target.value)} /></label>
                <FileDrop label="Choose your CV" hint="PDF, Word or text, up to 5 MB" files={files} onFiles={(chosen) => { setFiles(chosen); setError('') }} />
                <Problem>{error}</Problem>
                <Button className="wide" busy={busy} working="Sending…">Send application</Button>
                <HowItIsRead />
              </form>
            )}
        </section>
      </div>
    </main>
  )
}
