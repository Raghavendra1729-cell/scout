import { useEffect, useState } from 'react'
import * as api from '../api.js'

const KINDS = { must: 'Must have', good: 'Good to have' }
const BLANK = { kind: 'must', text: '' }
const when = (time) => new Date(time).toLocaleString()

function RuleList({ rules }) {
  return (
    <ul>
      {rules.map((rule) => (
        <li key={rule.key}>
          <strong>{KINDS[rule.kind]}:</strong> <span>{rule.text}</span>
        </li>
      ))}
    </ul>
  )
}

function Summary({ candidate, latest }) {
  if (candidate.status === 'needs text') return 'Could not be read. Not judged.'
  if (candidate.status === 'failed' || candidate.status === 'waiting') return 'Check not finished. Not judged.'
  if (candidate.status === 'in progress') return 'Being checked…'
  const counts = `${candidate.met} met, ${candidate.not_met} not met, ${candidate.unclear} unclear`
  if (candidate.version >= latest) return counts
  return `${counts} (for rules version ${candidate.version}; the rules are now version ${latest})`
}

function Candidates({ jobId, latest, go }) {
  const [candidates, setCandidates] = useState([])
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.getCandidates(jobId).then((answer) => setCandidates(answer.candidates)).catch((problem) => setError(problem.message))
  }, [jobId])

  async function upload(event) {
    event.preventDefault()
    if (!file) return setError('Choose a file first.')
    setBusy(true)
    setError('')
    try {
      const answer = await api.uploadCv(jobId, file)
      go(`/candidates/${answer.candidate_id}`)
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  return (
    <section>
      <h2>Candidates</h2>
      <form onSubmit={upload}>
        <label>
          CV file (PDF, Word or text, up to 5 MB)
          <input type="file" accept=".pdf,.docx,.txt" onChange={(e) => setFile(e.target.files[0])} />
        </label>
        {error && <p role="alert">{error}</p>}
        <button disabled={busy}>{busy ? 'Checking… this can take half a minute' : 'Check this CV'}</button>
      </form>
      <ul>
        {candidates.map((candidate) => (
          <li key={candidate.id}>
            <a href={`/candidates/${candidate.id}`}>{candidate.name || candidate.file_name}</a>{' '}
            <span className="hint"><Summary candidate={candidate} latest={latest} /></span>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function Job({ id, go }) {
  const [job, setJob] = useState(null)
  const [rules, setRules] = useState(null) // null when the rules are not being edited
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)

  async function load() {
    const loaded = await api.getJob(id)
    setJob(loaded)
    const editing = loaded.versions.length === 0 || loaded.unapproved_changes
    setRules(editing ? (loaded.draft.length ? loaded.draft : [BLANK]) : null)
  }

  useEffect(() => {
    load().catch((problem) => setError(problem.message))
  }, [id])

  if (!job) return error ? <p role="alert">{error}</p> : <p>Loading…</p>

  const [latest, ...earlier] = job.versions
  const filled = () => rules.filter((r) => r.text.trim()).map((r) => ({ kind: r.kind, text: r.text }))
  const change = (index, part) => {
    setRules(rules.map((rule, i) => (i === index ? { ...rule, ...part } : rule)))
    setNotice('')
  }

  async function act(action) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await action()
    } catch (problem) {
      setError(problem.message) // what was typed stays on screen
    }
    setBusy(false)
  }

  const approve = (event) => {
    event.preventDefault()
    act(async () => {
      await api.approveRules(id, filled(), latest?.number ?? 0)
      await load()
    })
  }

  const save = () =>
    act(async () => {
      await api.saveRules(id, filled())
      setJob(await api.getJob(id)) // so that reopening the editor shows this draft
      setNotice('Draft saved. It is not approved yet.')
    })

  return (
    <>
      <h1>{job.title}</h1>
      <details>
        <summary>Job description</summary>
        <p className="pasted">{job.description}</p>
      </details>

      {rules ? (
        <form onSubmit={approve}>
          <h2>{latest ? `Change the rules (version ${latest.number} stays as it is)` : 'Write the rules'}</h2>
          <p className="hint">Candidates will be checked against these. A must-have is required; a good-to-have is a bonus.</p>
          {rules.map((rule, index) => (
            <div className="rule" key={index}>
              <select aria-label={`Type of rule ${index + 1}`} value={rule.kind} onChange={(e) => change(index, { kind: e.target.value })}>
                <option value="must">{KINDS.must}</option>
                <option value="good">{KINDS.good}</option>
              </select>
              <input aria-label={`Rule ${index + 1}`} value={rule.text} maxLength={500} onChange={(e) => change(index, { text: e.target.value })} />
              <button type="button" className="quiet" aria-label={`Remove rule ${index + 1}`} onClick={() => setRules(rules.filter((_, i) => i !== index))}>
                Remove
              </button>
            </div>
          ))}
          {rules.length < 30 && (
            <button type="button" className="quiet" onClick={() => setRules([...rules, BLANK])}>Add a rule</button>
          )}
          {error && <p role="alert">{error}</p>}
          {notice && <p role="status">{notice}</p>}
          <p>
            <button disabled={busy}>Approve rules</button>{' '}
            <button type="button" className="quiet" disabled={busy} onClick={save}>Save draft</button>{' '}
            {latest && <button type="button" className="quiet" onClick={() => setRules(null)}>Close</button>}
          </p>
        </form>
      ) : (
        <section>
          <h2>Approved rules</h2>
          <p>Version {latest.number} approved by {latest.approved_by} on {when(latest.approved_at)}.</p>
          <RuleList rules={latest.rules} />
          <button className="quiet" onClick={() => setRules(job.draft)}>Change rules</button>
        </section>
      )}

      {!rules && <Candidates jobId={id} latest={latest.number} go={go} />}

      {earlier.length > 0 && (
        <section>
          <h2>Earlier versions</h2>
          {earlier.map((version) => (
            <details key={version.number}>
              <summary>Version {version.number}, approved by {version.approved_by} on {when(version.approved_at)}</summary>
              <RuleList rules={version.rules} />
            </details>
          ))}
        </section>
      )}
    </>
  )
}
