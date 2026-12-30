import { useState } from 'react'
import * as api from '../api.js'
import { Button, FileDrop, Problem } from '../ui.jsx'

export default function NewJob({ go }) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [files, setFiles] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('') // '', 'reading' or 'saving'

  async function read(chosen) {
    setFiles(chosen)
    setBusy('reading')
    setError('')
    try {
      setDescription((await api.readJobFile(chosen[0])).text)
    } catch (problem) {
      setError(problem.message)
      setFiles([])
    }
    setBusy('')
  }

  async function submit(event) {
    event.preventDefault()
    setBusy('saving')
    setError('')
    try {
      go(`/jobs/${(await api.addJob(title, description)).id}`)
    } catch (problem) {
      setError(problem.message)
      setBusy('')
    }
  }

  return (
    <main className="job new-job">
      <h1>Add a job</h1>
      <form className="job-columns" onSubmit={submit}>
        <div className="new-job-words">
          <label>
            Job title
            <input value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} />
          </label>
          <label>
            Job description
            <textarea rows={13} value={description} onChange={(e) => setDescription(e.target.value)} required maxLength={50000}
              placeholder="Paste it here, or write a few lines in your own words." />
          </label>
          <Problem>{error}</Problem>
          <Button busy={busy === 'saving'} working="Saving…" disabled={busy === 'reading'}>Save and continue</Button>
        </div>
        <aside>
          <FileDrop label="Or upload the description" hint="PDF, Word or text. Its words go into the box for you to look over." files={files} onFiles={read} />
          {busy === 'reading' && <p role="status">Reading the file…</p>}
          <section>
            <h3>What happens next</h3>
            <ol className="plain-steps">
              <li>Scout asks up to three questions about what is missing.</li>
              <li>It drafts the rules, and shows every line it left out.</li>
              <li>You change what you like and approve them. Only then are CVs checked.</li>
            </ol>
          </section>
        </aside>
      </form>
    </main>
  )
}
