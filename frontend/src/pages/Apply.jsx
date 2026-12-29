import { useEffect, useState } from 'react'
import * as api from '../api.js'
import { Button, Problem } from '../ui.jsx'

/** The public apply page. No login: the link is all that is needed. */
export default function Apply({ token }) {
  const [page, setPage] = useState(null)
  const [name, setName] = useState('')
  const [contact, setContact] = useState('')
  const [file, setFile] = useState(null)
  const [sent, setSent] = useState(null) // the answer to the application, once it is in
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.getApplyPage(token).then(setPage).catch((problem) => setError(problem.message))
  }, [token])

  async function send(event) {
    event.preventDefault()
    const missing = [!name.trim() && 'your name', !contact.trim() && 'an email or phone number', !file && 'your CV file'].filter(Boolean)
    if (missing.length) return setError(`Please add ${new Intl.ListFormat('en-GB').format(missing)}.`)
    setBusy(true)
    setError('')
    try {
      setSent(await api.sendApplication(token, name, contact, file))
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  if (!page) return error ? <Problem>{error}</Problem> : <p>Loading…</p>

  return (
    <>
      <h1>{page.title}</h1>
      <p className="pasted">{page.advert}</p>
      {!page.open && <p className="warning">This job is no longer taking applications.</p>}
      {page.open && sent && (sent.unreadable ? (
        <p className="verdict check">Thank you. We have received your file, but could not read the text in it. It may be a scan or a damaged file.
          The hiring team can see it and may ask you for another copy. You can close this page.</p>
      ) : (
        <p className="verdict met">Thank you. We have received your application. A person from the hiring team will be in touch. You can close this page.</p>
      ))}
      {page.open && !sent && (
        <section>
          <form onSubmit={send} noValidate>
            <h2>Apply</h2>
            <p className="panel">
              An AI reads your CV and compares it with the requirements, with your name and contact details hidden from it.
              A person decides, not the AI. Your CV and details are saved for the hiring team.
            </p>
            <label>Your name<input value={name} maxLength={80} autoComplete="name" onChange={(e) => setName(e.target.value)} /></label>
            <label>Email or phone<input value={contact} maxLength={200} onChange={(e) => setContact(e.target.value)} /></label>
            <label>
              Your CV (PDF, Word or text, up to 5 MB)
              <input type="file" accept=".pdf,.docx,.txt" onChange={(e) => { setFile(e.target.files[0]); setError('') }} />
            </label>
            <Problem>{error}</Problem>
            <div className="buttons">
              <Button className="wide" busy={busy} working="Sending…">Send application</Button>
            </div>
          </form>
        </section>
      )}
    </>
  )
}
