import { useEffect, useState } from 'react'
import * as api from '../api.js'

const KINDS = { must: 'Must have', good: 'Good to have' }
const BLANK = { kind: 'must', text: '', question: '', ask: false }
const when = (time) => new Date(time).toLocaleString()

function RuleList({ rules }) {
  return (
    <ul>
      {rules.map((rule) => (
        <li key={rule.key}>
          <strong>{KINDS[rule.kind]}:</strong> <span>{rule.text}</span>
          {rule.ask && <div className="hint">Asked in the interview, not checked in the CV.</div>}
          {rule.question && <div className="hint">Interview question: {rule.question}</div>}
        </li>
      ))}
    </ul>
  )
}

const CHATS = { invited: 'Invited to chat', started: 'Chat started', finished: 'Chat to assess', assessed: 'Chat done', 'wants person': 'Asked for a person' }
const GROUPS = [['met', 'All CV must-haves met'], ['check', 'Needs checking'], ['not_met', 'A must-have not met'], [null, 'Not checked']]

function Summary({ candidate, latest }) {
  if (candidate.status === 'needs text') return 'Could not be read. Not judged.'
  if (candidate.status === 'failed') return 'Check failed. Not judged.'
  if (candidate.status === 'waiting') return 'Waiting to be checked.'
  if (candidate.status === 'in progress') return 'Being checked…'
  const counts = [`${candidate.met} met, ${candidate.not_met} not met, ${candidate.unclear} unclear`]
  if (candidate.good_total) counts.push(`${candidate.good_met} of ${candidate.good_total} good-to-haves`)
  const older = candidate.version < latest ? ` (for rules version ${candidate.version}; the rules are now version ${latest})` : ''
  return counts.join(' · ') + older
}

function summary({ total, checked, pending, needs_text: unread, failed }) {
  const parts = [`${checked} of ${total} checked.`]
  if (pending) parts.push(`${pending} still to do.`)
  if (unread) parts.push(`${unread} could not be read.`)
  if (failed) parts.push(`${failed} failed.`)
  return parts.join(' ')
}

function Candidates({ jobId, latest }) {
  const [listing, setListing] = useState(null)
  const [files, setFiles] = useState([])
  const [refused, setRefused] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = () => api.getCandidates(jobId).then(setListing).catch((problem) => setError(problem.message))

  useEffect(() => {
    load()
  }, [jobId, latest])

  // While anything is waiting, look again every couple of seconds.
  useEffect(() => {
    if (!listing?.progress?.pending) return
    const timer = setTimeout(load, 2000)
    return () => clearTimeout(timer)
  }, [listing])

  async function upload(event) {
    event.preventDefault()
    const form = event.target
    if (!files.length) return setError('Choose at least one file first.')
    if (files.length > 30) return setError('Upload at most 30 CVs at a time.')
    setBusy(true)
    setError('')
    setRefused([])
    try {
      setRefused((await api.uploadCvs(jobId, files)).refused)
      setFiles([])
      form.reset()
      await load()
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  const candidates = listing?.candidates ?? []
  const progress = listing?.progress

  return (
    <section>
      <h2>Candidates</h2>
      <form onSubmit={upload}>
        <label>
          CV files (PDF, Word or text, up to 30, 5 MB each)
          <input type="file" multiple accept=".pdf,.docx,.txt" onChange={(e) => setFiles([...e.target.files])} />
        </label>
        {error && <p role="alert">{error}</p>}
        <button disabled={busy}>{busy ? 'Uploading…' : 'Upload and check'}</button>
      </form>
      {refused.length > 0 && (
        <div className="warning">
          <strong>Not added:</strong>
          <ul>{refused.map((item) => <li key={item.file_name}>{item.file_name}: {item.why}</li>)}</ul>
        </div>
      )}
      {progress?.total > 0 && (
        <>
          <progress max={progress.total} value={progress.checked} />
          <p role="status">{summary(progress)}</p>
        </>
      )}
      {GROUPS.map(([group, title]) => {
        const members = candidates.filter((c) => (c.group ?? null) === group)
        return members.length > 0 && (
          <div key={title}>
            <h3>{title} ({members.length})</h3>
            <ul>
              {members.map((candidate) => (
                <li key={candidate.id}>
                  <a href={`/candidates/${candidate.id}`}>{candidate.name || candidate.file_name}</a>{' '}
                  {candidate.decision && <strong>Decided {candidate.decision === 'yes' ? 'Yes' : 'No'} </strong>}
                  <span className="hint"><Summary candidate={candidate} latest={latest} /></span>
                  {candidate.chat && <span className="badge">{CHATS[candidate.chat]}</span>}
                  {candidate.said_in_chat > 0 && <span className="hint"> · {candidate.said_in_chat} said in chat</span>}
                </li>
              ))}
            </ul>
          </div>
        )
      })}
    </section>
  )
}

function Refused({ items }) {
  if (!items?.length) return null
  return (
    <div className="warning">
      <strong>Scout will not use this:</strong>
      <ul>
        {items.map((item, index) => (
          <li key={index}><q>{item.text}</q>. {item.why}</li>
        ))}
      </ul>
      <p className="hint">It is saved in the record.</p>
    </div>
  )
}

function Intake({ id, known, onDrafted, onManual }) {
  const [questions, setQuestions] = useState(known ?? null)
  const [answers, setAnswers] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (questions) return
    api.askQuestions(id).then((answer) => setQuestions(answer.questions)).catch((problem) => setError(problem.message))
  }, [id])

  async function draft(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.draftRules(id, questions.map((_, i) => answers[i] ?? ''))
      await onDrafted()
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  return (
    <form onSubmit={draft}>
      <h2>A few questions before drafting the rules</h2>
      {!questions && !error && <p>Scout is reading the job description…</p>}
      {questions?.length === 0 && <p>Scout has no questions: the description says enough.</p>}
      {questions?.map((question, index) => (
        <label key={question}>
          {question}
          <input value={answers[index] ?? ''} maxLength={2000}
            onChange={(e) => setAnswers(Object.assign([...answers], { [index]: e.target.value }))} />
        </label>
      ))}
      {error && <p role="alert">{error}</p>}
      {questions && <button disabled={busy}>{busy ? 'Drafting…' : 'Draft the rules'}</button>}{' '}
      <button type="button" className="quiet" onClick={onManual}>Write the rules myself</button>
    </form>
  )
}

function Advert({ job, id, latest, reload }) {
  const [words, setWords] = useState(null) // what is being edited, or null
  const [error, setError] = useState('')
  const [refused, setRefused] = useState(null)
  const [busy, setBusy] = useState(false)
  const advert = job.advert

  async function act(action) {
    setBusy(true)
    setError('')
    setRefused(null)
    try {
      await action()
    } catch (problem) {
      setError(problem.message)
      setRefused(problem.refused)
    }
    setBusy(false)
  }

  const draft = () => act(async () => setWords(await api.draftAdvert(id)))
  const approve = (event) => {
    event.preventDefault()
    act(async () => {
      await api.approveAdvert(id, words)
      await reload()
      setWords(null)
    })
  }
  const close = (closed) => act(async () => {
    await api.closeJob(id, closed)
    await reload()
  })

  return (
    <section>
      <h2>Advert and apply link</h2>
      {job.closed && <p className="warning">This job is closed: the apply link takes no applications.</p>}
      {words ? (
        <form onSubmit={approve}>
          <label>Job advert<textarea rows="10" value={words.advert} onChange={(e) => setWords({ ...words, advert: e.target.value })} /></label>
          <label>Outreach message<textarea rows="4" value={words.outreach} onChange={(e) => setWords({ ...words, outreach: e.target.value })} /></label>
          <button disabled={busy}>Approve these words</button>{' '}
          <button type="button" className="quiet" onClick={() => setWords(null)}>Cancel</button>
        </form>
      ) : advert ? (
        <>
          <p>Apply link: <span className="box">{window.location.origin + advert.apply_path}</span></p>
          {advert.rules_version < latest && <p className="warning">This advert was written from rules version {advert.rules_version}.</p>}
          <details>
            <summary>The advert and outreach message, approved by {advert.approved_by}</summary>
            <p className="pasted box">{advert.advert}</p>
            <p className="pasted box">{`${advert.outreach}\n\nApply here: ${window.location.origin + advert.apply_path}`}</p>
          </details>
          <p>
            <button className="quiet" disabled={busy} onClick={() => setWords({ advert: advert.advert, outreach: advert.outreach })}>Edit</button>{' '}
            <button className="quiet" disabled={busy} onClick={draft}>Draft again</button>{' '}
            <button className="quiet" disabled={busy} onClick={() => close(!job.closed)}>{job.closed ? 'Reopen this job' : 'Close this job'}</button>
          </p>
        </>
      ) : (
        <p>
          <button className="quiet" disabled={busy} onClick={draft}>{busy ? 'Writing…' : 'Draft the advert'}</button>{' '}
          <span className="hint">Written from the approved rules. Nothing is public until you approve it.</span>
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <Refused items={refused} />
    </section>
  )
}

export default function Job({ id }) {
  const [job, setJob] = useState(null)
  const [rules, setRules] = useState(null) // null when the rules are not being edited
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [manual, setManual] = useState(false)
  const [refused, setRefused] = useState(null)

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
  const filled = () => rules.filter((r) => r.text.trim()).map((r) => ({ kind: r.kind, text: r.text, question: r.question ?? '', ask: !!r.ask }))
  // A new job with nothing written yet starts with Scout's questions.
  const intake = !latest && !manual && job.draft.length === 0 && !job.intake?.answers
  const change = (index, part) => {
    setRules(rules.map((rule, i) => (i === index ? { ...rule, ...part } : rule)))
    setNotice('')
  }

  async function act(action) {
    setBusy(true)
    setError('')
    setNotice('')
    setRefused(null)
    try {
      await action()
    } catch (problem) {
      setError(problem.message) // what was typed stays on screen
      setRefused(problem.refused)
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

      {intake ? (
        <Intake id={id} known={job.intake?.questions} onDrafted={load} onManual={() => setManual(true)} />
      ) : rules ? (
        <form onSubmit={approve}>
          <h2>{latest ? `Change the rules (version ${latest.number} stays as it is)` : 'Write the rules'}</h2>
          <p className="hint">Candidates will be checked against these. A must-have is required; a good-to-have is a bonus.</p>
          {!latest && <Refused items={job.intake?.refused} />}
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
              <input className="question" aria-label={`Interview question for rule ${index + 1}`} placeholder="Interview question (same for every candidate)"
                value={rule.question ?? ''} maxLength={500} onChange={(e) => change(index, { question: e.target.value })} />
              <label className="check">
                <input type="checkbox" checked={!!rule.ask} aria-label={`Ask rule ${index + 1} in the interview, do not check the CV`}
                  onChange={(e) => change(index, { ask: e.target.checked })} />{' '}
                Ask in the interview, do not check the CV
              </label>
            </div>
          ))}
          {rules.length < 30 && (
            <button type="button" className="quiet" onClick={() => setRules([...rules, BLANK])}>Add a rule</button>
          )}
          {error && <p role="alert">{error}</p>}
          <Refused items={refused} />
          {notice && <p role="status">{notice}</p>}
          <p>
            <button disabled={busy}>{busy ? 'Checking…' : 'Approve rules'}</button>{' '}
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

      {!rules && <Advert job={job} id={id} latest={latest.number} reload={load} />}

      {!rules && <Candidates jobId={id} latest={latest.number} />}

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
