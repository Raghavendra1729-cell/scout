import { useEffect, useState } from 'react'
import * as api from '../api.js'
import { Button, Copy, GROUPS, Problem, Tally, cap, when } from '../ui.jsx'

const KINDS = { must: 'Must have', good: 'Good to have' }
const BLANK = { kind: 'must', text: '', question: '', ask: false }

function RuleList({ rules }) {
  return (
    <ul className="rule-list">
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

const LISTED = [...Object.entries(GROUPS), [null, 'Not checked']]

function Summary({ candidate, latest }) {
  if (candidate.status === 'needs text') return 'Could not be read. Not judged.'
  if (candidate.status === 'failed') return 'Check failed. Not judged.'
  if (candidate.status === 'waiting') return 'Waiting to be checked.'
  if (candidate.status === 'in progress') return 'Being checked…'
  const outcomes = ['met', 'not met', 'unclear'].flatMap((outcome) => Array(candidate[outcome.replace(' ', '_')]).fill(outcome))
  return (
    <>
      <Tally outcomes={outcomes} />
      <span>{`Must-haves: ${candidate.met} met, ${candidate.not_met} not met, ${candidate.unclear} unclear`}</span>
      {candidate.good_total > 0 && <span className="hint below">{candidate.good_met} of {candidate.good_total} good-to-haves</span>}
      {candidate.version < latest && <span className="hint">{` (for rules version ${candidate.version}; the rules are now version ${latest})`}</span>}
    </>
  )
}

function Person({ candidate, latest }) {
  const href = `/candidates/${candidate.id}`
  return (
    <li>
      <a href={href}>{candidate.name || candidate.file_name}</a>
      <div>
        {candidate.decision && <strong>Decided {candidate.decision === 'yes' ? 'Yes' : 'No'}. </strong>}
        <Summary candidate={candidate} latest={latest} />
        {candidate.said_in_chat > 0 && <span className="hint below">{candidate.said_in_chat} said in chat</span>}
      </div>
      {candidate.next && (candidate.next_is_yours
        ? <a className="todo" href={href}>{cap(candidate.next)}</a>
        : <span className="waiting">{cap(candidate.next)}</span>)}
    </li>
  )
}

function summary({ total, checked, pending, needs_text: unread, failed }) {
  const parts = [`${checked} of ${total} checked.`]
  if (pending) parts.push(`${pending} still to do.`)
  if (unread) parts.push(`${unread} could not be read.`)
  if (failed) parts.push(`${failed} failed.`)
  return parts.join(' ')
}

function Candidates({ jobId, latest, onListed }) {
  const [listing, setListing] = useState(null)
  const [files, setFiles] = useState([])
  const [refused, setRefused] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = () => api.getCandidates(jobId).then((found) => {
    setListing(found)
    onListed(found.candidates)
  }).catch((problem) => setError(`${problem.message} Reload the page to try again.`))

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
    if (files.length > 30) return setError('Choose at most 30 CVs at a time.')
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
    <section id="candidates">
      <h2>Candidates</h2>
      <form className="panel" onSubmit={upload}>
        <label>
          CV files (PDF, Word or text, up to 30, 5 MB each)
          <input type="file" multiple accept=".pdf,.docx,.txt" onChange={(e) => setFiles([...e.target.files])} />
        </label>
        <Problem>{error}</Problem>
        <Button busy={busy} working="Uploading…">Upload and check</Button>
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
      {listing && candidates.length === 0 && <p className="hint">No CVs yet. Choose files above, or share the apply link.</p>}
      {candidates.length > 0 && LISTED.map(([group, title]) => {
        const members = candidates.filter((c) => (c.group ?? null) === group)
        if (!group && !members.length) return null
        return (
          <div key={title}>
            <h3>{title} ({members.length})</h3>
            {members.length === 0 && <p className="hint">Nobody.</p>}
            <ul className="rows people">
              {members.map((candidate) => <Person key={candidate.id} candidate={candidate} latest={latest} />)}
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
    <form id="rules" onSubmit={draft}>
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
      <Problem>{error}</Problem>
      <div className="buttons">
        {questions && <Button busy={busy} working="Drafting, this takes a moment…">Draft the rules</Button>}
        <button type="button" className="quiet" onClick={onManual}>Write the rules myself</button>
      </div>
    </form>
  )
}

function Advert({ job, id, latest, reload }) {
  const [words, setWords] = useState(null) // what is being edited, or null
  const [error, setError] = useState('')
  const [refused, setRefused] = useState(null)
  const [busy, setBusy] = useState('')
  const advert = job.advert
  const link = advert && window.location.origin + advert.apply_path
  const outreach = advert && `${advert.outreach}\n\nApply here: ${link}`

  async function act(name, action) {
    setBusy(name)
    setError('')
    setRefused(null)
    try {
      await action()
    } catch (problem) {
      setError(problem.message)
      setRefused(problem.refused)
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

  return (
    <section id="advert">
      <h2>Advert and apply link</h2>
      {job.closed && <p className="warning">This job is closed: the apply link takes no applications.</p>}
      {words ? (
        <form onSubmit={approve}>
          <label>Job advert<textarea rows="10" value={words.advert} onChange={(e) => setWords({ ...words, advert: e.target.value })} /></label>
          <label>Outreach message<textarea rows="4" value={words.outreach} onChange={(e) => setWords({ ...words, outreach: e.target.value })} /></label>
          <div className="buttons">
            <Button busy={busy === 'approve'} working="Checking the words…">Approve these words</Button>
            <button type="button" className="quiet" onClick={() => setWords(null)}>Cancel</button>
          </div>
        </form>
      ) : advert ? (
        <>
          <p>Anyone with this link can apply:<br /><a href={advert.apply_path} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>{link}</a></p>
          <div className="buttons"><Copy text={link}>Copy apply link</Copy></div>
          {advert.rules_version < latest && <p className="warning">This advert was written from rules version {advert.rules_version}. Press Draft again to update it.</p>}
          <details>
            <summary>The advert and outreach message, approved by {advert.approved_by}</summary>
            <p className="pasted panel">{advert.advert}</p>
            <p className="pasted panel">{outreach}</p>
            <Copy text={outreach}>Copy outreach message</Copy>
          </details>
          <div className="buttons">
            <button type="button" className="quiet" onClick={() => setWords({ advert: advert.advert, outreach: advert.outreach })}>Edit</button>
            <Button type="button" className="quiet" busy={busy === 'draft'} working="Writing…" onClick={draft}>Draft again</Button>
            <Button type="button" className="quiet" busy={busy === 'close'} onClick={close}>{job.closed ? 'Reopen this job' : 'Close this job'}</Button>
          </div>
        </>
      ) : (
        <>
          <p className="hint">Scout writes it from the approved rules. Nothing is public until you approve it.</p>
          <Button type="button" className="quiet" busy={busy === 'draft'} working="Writing…" onClick={draft}>Draft the advert</Button>
        </>
      )}
      <Problem>{error}</Problem>
      <Refused items={refused} />
    </section>
  )
}

/** Rules, advert, candidates: what is done and what comes next. */
function Steps({ job, editing, people }) {
  const approved = job.versions.length > 0 && !editing
  const next = !approved ? 'rules' : job.advert || people.length ? 'candidates' : 'advert'
  const yours = people.filter((person) => person.next_is_yours).length
  const state = {
    rules: approved ? 'Done' : 'Next',
    advert: job.advert ? 'Done' : next === 'advert' ? 'Next' : approved ? 'Optional' : 'Later',
    candidates: next === 'candidates' ? 'Next' : approved ? 'Ready' : 'Later',
  }
  const tip = {
    rules: job.versions.length ? 'Check your changes and approve them, or press Close.' : 'Agree the rules candidates are checked against.',
    advert: 'Draft the advert to get an apply link, or go straight to uploading CVs below.',
    candidates: !people.length ? 'Upload CVs below, or share the apply link.'
      : yours ? `${yours} ${yours === 1 ? 'person is' : 'people are'} waiting for you below.` : 'Nothing needs you right now.',
  }[next]

  return (
    <>
      <ol className="steps">
        {[['rules', 'Rules'], ['advert', 'Advert'], ['candidates', 'Candidates']].map(([key, title]) => (
          <li key={key} className={state[key].toLowerCase()}>
            <a href={`#${key}`}>{title}</a>
            <span>{state[key]}</span>
          </li>
        ))}
      </ol>
      <p>{tip}</p>
    </>
  )
}

export default function Job({ id }) {
  const [job, setJob] = useState(null)
  const [rules, setRules] = useState(null) // null when the rules are not being edited
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState('')
  const [manual, setManual] = useState(false)
  const [refused, setRefused] = useState(null)
  const [people, setPeople] = useState([])

  async function load() {
    const loaded = await api.getJob(id)
    setJob(loaded)
    const editing = loaded.versions.length === 0 || loaded.unapproved_changes
    setRules(editing ? (loaded.draft.length ? loaded.draft : [BLANK]) : null)
  }

  useEffect(() => {
    load().catch((problem) => setError(problem.message))
  }, [id])

  if (!job) return error ? <Problem>{error}</Problem> : <p>Loading…</p>

  const [latest, ...earlier] = job.versions
  const filled = () => rules.filter((r) => r.text.trim()).map((r) => ({ kind: r.kind, text: r.text, question: r.question ?? '', ask: !!r.ask }))
  // A new job with nothing written yet starts with Scout's questions.
  const intake = !latest && !manual && job.draft.length === 0 && !job.intake?.answers
  const change = (index, part) => {
    setRules(rules.map((rule, i) => (i === index ? { ...rule, ...part } : rule)))
    setNotice('')
  }

  async function act(name, action) {
    setBusy(name)
    setError('')
    setNotice('')
    setRefused(null)
    try {
      await action()
    } catch (problem) {
      setError(problem.message) // what was typed stays on screen
      setRefused(problem.refused)
    }
    setBusy('')
  }

  const approve = (event) => {
    event.preventDefault()
    act('approve', async () => {
      await api.approveRules(id, filled(), latest?.number ?? 0)
      await load()
    })
  }

  const save = () =>
    act('save', async () => {
      await api.saveRules(id, filled())
      setJob(await api.getJob(id)) // so that reopening the editor shows this draft
      setNotice('Draft saved. It is not approved yet.')
    })

  return (
    <>
      <p><a href="/">← Home</a></p>
      <h1>{job.title}</h1>
      <Steps job={job} editing={!!rules} people={people} />
      <details>
        <summary>Job description</summary>
        <p className="pasted panel">{job.description}</p>
      </details>

      {intake ? (
        <Intake id={id} known={job.intake?.questions} onDrafted={load} onManual={() => setManual(true)} />
      ) : rules ? (
        <form id="rules" onSubmit={approve}>
          <h2>{latest ? `Change the rules (version ${latest.number} stays as it is)` : job.intake?.answers ? 'Check the rules Scout drafted' : 'Write the rules'}</h2>
          <p className="hint">Candidates will be checked against these. A must-have is required; a good-to-have is a bonus.</p>
          {!latest && <Refused items={job.intake?.refused} />}
          {rules.map((rule, index) => (
            <div className="rule" key={index}>
              <select aria-label={`Type of rule ${index + 1}`} value={rule.kind} onChange={(e) => change(index, { kind: e.target.value })}>
                <option value="must">{KINDS.must}</option>
                <option value="good">{KINDS.good}</option>
              </select>
              <input aria-label={`Rule ${index + 1}`} placeholder="Something the person has done or holds" value={rule.text} maxLength={500}
                onChange={(e) => change(index, { text: e.target.value })} />
              <button type="button" className="plain" aria-label={`Remove rule ${index + 1}`} onClick={() => setRules(rules.filter((_, i) => i !== index))}>
                Remove
              </button>
              <label className="question">
                Interview question
                <input aria-label={`Interview question for rule ${index + 1}`} placeholder="Asked in the same words to every candidate"
                  value={rule.question ?? ''} maxLength={500} onChange={(e) => change(index, { question: e.target.value })} />
              </label>
              <label className="check">
                <input type="checkbox" checked={!!rule.ask} aria-label={`Ask rule ${index + 1} in the interview, do not check the CV`}
                  onChange={(e) => change(index, { ask: e.target.checked })} />
                Ask in the interview, do not check the CV
              </label>
            </div>
          ))}
          {rules.length < 30 && (
            <div className="buttons">
              <button type="button" className="quiet" onClick={() => setRules([...rules, BLANK])}>Add a rule</button>
            </div>
          )}
          <Problem>{error}</Problem>
          <Refused items={refused} />
          {notice && <p role="status">{notice}</p>}
          <div className="buttons">
            <Button busy={busy === 'approve'} working="Checking the wording…" disabled={!!busy}>Approve rules</Button>
            <Button type="button" className="quiet" busy={busy === 'save'} working="Saving…" disabled={!!busy} onClick={save}>Save draft</Button>
            {latest && <button type="button" className="quiet" onClick={() => setRules(null)}>Close</button>}
          </div>
        </form>
      ) : (
        <section id="rules">
          <h2>Approved rules</h2>
          <p>Version {latest.number} approved by {latest.approved_by} on {when(latest.approved_at)}.</p>
          <details open={people.length === 0}>
            <summary>The {latest.rules.length} {latest.rules.length === 1 ? 'rule' : 'rules'}</summary>
            <RuleList rules={latest.rules} />
          </details>
          <button type="button" className="quiet" onClick={() => setRules(job.draft)}>Change rules</button>
        </section>
      )}

      {!rules && latest && <Advert job={job} id={id} latest={latest.number} reload={load} />}

      {!rules && latest && <Candidates jobId={id} latest={latest.number} onListed={setPeople} />}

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
