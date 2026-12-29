import { useEffect, useState } from 'react'
import * as api from '../api.js'

/** The public apply page. No login: the link is all that is needed. */
export default function Apply({ token }) {
  const [page, setPage] = useState(null)
  const [name, setName] = useState('')
  const [contact, setContact] = useState('')
  const [file, setFile] = useState(null)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.getApplyPage(token).then(setPage).catch((problem) => setError(problem.message))
  }, [token])

  async function send(event) {
    event.preventDefault()
    if (!name.trim() || !contact.trim() || !file) return setError('Give your name, an email or phone number, and your CV.')
    setBusy(true)
    setError('')
    try {
      await api.sendApplication(token, name, contact, file)
      setSent(true)
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  if (!page) return error ? <p role="alert">{error}</p> : <p>Loading…</p>

  return (
    <>
      <h1>{page.title}</h1>
      <p className="pasted">{page.advert}</p>
      {!page.open && <p className="warning">This job is no longer taking applications.</p>}
      {page.open && sent && <p className="next">Thank you. We have received your application. A person from the hiring team will be in touch.</p>}
      {page.open && !sent && (
        <form onSubmit={send}>
          <h2>Apply</h2>
          <p className="box">
            An AI reads your CV and compares it with the requirements, with your name and contact details hidden from it.
            A person decides, not the AI. Your CV and details are saved for the hiring team.
          </p>
          <label>Your name<input value={name} maxLength={200} onChange={(e) => setName(e.target.value)} /></label>
          <label>Email or phone<input value={contact} maxLength={200} onChange={(e) => setContact(e.target.value)} /></label>
          <label>
            Your CV (PDF, Word or text, up to 5 MB)
            <input type="file" accept=".pdf,.docx,.txt" onChange={(e) => setFile(e.target.files[0])} />
          </label>
          {error && <p role="alert">{error}</p>}
          <button disabled={busy}>{busy ? 'Sending…' : 'Send application'}</button>
        </form>
      )}
    </>
  )
}
