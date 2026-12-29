import { useState } from 'react'
import * as api from '../api.js'

export default function NewJob({ go }) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function upload(file) {
    if (!file) return
    setBusy(true)
    setError('')
    try {
      setDescription((await api.readJobFile(file)).text)
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const job = await api.addJob(title, description)
      go(`/jobs/${job.id}`)
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit}>
      <h1>Add a job</h1>
      <label>
        Job title
        <input value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} />
      </label>
      <label>
        Job description
        <textarea rows={14} value={description} onChange={(e) => setDescription(e.target.value)} required maxLength={50000} />
      </label>
      <label>
        Or upload it (PDF or Word)
        <input type="file" accept=".pdf,.docx,.txt" onChange={(e) => upload(e.target.files[0])} />
      </label>
      <p className="hint">Paste the job description, or upload it and check the text above.</p>
      {error && <p role="alert">{error}</p>}
      <button disabled={busy}>Save and continue</button>
    </form>
  )
}
