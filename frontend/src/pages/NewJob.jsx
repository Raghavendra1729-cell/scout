import { useState } from 'react'
import * as api from '../api.js'
import { Button, Problem } from '../ui.jsx'

export default function NewJob({ go }) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('') // '', 'reading' or 'saving'

  async function upload(file) {
    if (!file) return
    setBusy('reading')
    setError('')
    try {
      setDescription((await api.readJobFile(file)).text)
    } catch (problem) {
      setError(problem.message)
    }
    setBusy('')
  }

  async function submit(event) {
    event.preventDefault()
    setBusy('saving')
    setError('')
    try {
      const job = await api.addJob(title, description)
      go(`/jobs/${job.id}`)
    } catch (problem) {
      setError(problem.message)
      setBusy('')
    }
  }

  return (
    <form onSubmit={submit}>
      <p><a href="/">← Home</a></p>
      <h1>Add a job</h1>
      <p>Paste or upload the job description. A few lines are enough: Scout asks about what is missing.</p>
      <label>
        Job title
        <input value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} />
      </label>
      <label>
        Job description
        <textarea rows={12} value={description} onChange={(e) => setDescription(e.target.value)} required maxLength={50000} />
      </label>
      <label>
        Or upload it (PDF or Word)
        <input type="file" accept=".pdf,.docx,.txt" onChange={(e) => upload(e.target.files[0])} />
      </label>
      {busy === 'reading' && <p role="status">Reading the file…</p>}
      <Problem>{error}</Problem>
      <div className="buttons">
        <Button busy={busy === 'saving'} working="Saving…" disabled={busy === 'reading'}>Save and continue</Button>
      </div>
    </form>
  )
}
