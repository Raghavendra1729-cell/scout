import { useState } from 'react'
import * as api from '../../api.js'
import { Button, FileDrop, Problem } from '../../ui.jsx'

const MOST = 30

/** Drop CVs, press once, and the list below shows them being checked. */
export default function AddCvs({ id, onAdded, onClose }) {
  const [files, setFiles] = useState([])
  const [refused, setRefused] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function upload(event) {
    event.preventDefault()
    if (files.length > MOST) return setError(`Choose at most ${MOST} CVs at a time.`)
    setBusy(true)
    setError('')
    setRefused([])
    try {
      const answer = await api.uploadCvs(id, files)
      setFiles([])
      setRefused(answer.refused)
      await onAdded(answer.refused.length > 0)
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  return (
    <form className="add-cvs" onSubmit={upload}>
      <FileDrop label="Drop CVs here, or press to choose" hint={`PDF, Word or text. Up to ${MOST} at a time, 5 MB each.`} multiple files={files}
        onFiles={(chosen) => { setFiles(chosen); setError('') }} />
      <Problem>{error}</Problem>
      {refused.length > 0 && (
        <div className="note">
          <strong>Not added:</strong>
          <ul>{refused.map((item) => <li key={item.file_name}>{item.file_name}: {item.why}</li>)}</ul>
        </div>
      )}
      <div className="buttons">
        {files.length > 0 && <Button busy={busy} working="Uploading…">{files.length > 1 ? `Check ${files.length} CVs` : 'Check this CV'}</Button>}
        {onClose && <button type="button" className="quiet" disabled={busy} onClick={onClose}>Close</button>}
      </div>
    </form>
  )
}
