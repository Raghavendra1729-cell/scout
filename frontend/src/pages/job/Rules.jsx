import { useState } from 'react'
import { when } from '../../ui.jsx'
import Intake from './Intake.jsx'
import LeftOut from './LeftOut.jsx'
import RuleEditor from './RuleEditor.jsx'

const KINDS = [['must', 'Must have'], ['good', 'Good to have']]
export const BLANK = { kind: 'must', text: '', question: '', ask: false }

/** Approved rules, to read. Opening one shows its interview question. */
function RuleList({ rules }) {
  return KINDS.map(([kind, title]) => {
    const listed = rules.filter((rule) => rule.kind === kind)
    return listed.length > 0 && (
      <section key={kind}>
        <h3>{title}</h3>
        <ul className="rule-read">
          {listed.map((rule) => (
            <li key={rule.key}>
              <details>
                <summary>{rule.text}{rule.ask && <span className="hint"> Asked in the chat, not checked in the CV</span>}</summary>
                <p>{rule.question ? <>Interview question: {rule.question}</> : 'No interview question.'}</p>
              </details>
            </li>
          ))}
        </ul>
      </section>
    )
  })
}

/** The rules tab: Scout's questions for a new job, then the editor, then the approved rules. */
export default function Rules({ id, job, reload, onApproved }) {
  const [latest, ...earlier] = job.versions
  const [editing, setEditing] = useState(!latest || job.unapproved_changes)
  const [manual, setManual] = useState(false)
  const [added, setAdded] = useState(null) // a left out line the manager wants as a rule after all
  const intake = job.intake ?? {}
  const asking = !latest && !manual && job.draft.length === 0 && !intake.answers

  return (
    <div className="job-columns">
      <div>
        {asking ? <Intake id={id} known={intake.questions} onDrafted={reload} onManual={() => setManual(true)} />
          : editing ? (
            <RuleEditor id={id} start={job.draft.length ? job.draft : [BLANK]} latest={latest} drafted={!!intake.answers} added={added}
              onSaved={reload} onApproved={async () => { await onApproved(); setEditing(false) }} onClose={latest && (() => setEditing(false))} />
          ) : (
            <>
              <div className="section-top">
                <p>Version {latest.number} approved by {latest.approved_by} on {when(latest.approved_at)}. Every CV is checked against these.</p>
                <button type="button" className="quiet" onClick={() => setEditing(true)}>Change rules</button>
              </div>
              <RuleList rules={latest.rules} />
              {earlier.length > 0 && (
                <section className="earlier">
                  <h3>Earlier versions</h3>
                  {earlier.map((version) => (
                    <details key={version.number}>
                      <summary>Version {version.number}, approved by {version.approved_by} on {when(version.approved_at)}</summary>
                      <RuleList rules={version.rules} />
                    </details>
                  ))}
                </section>
              )}
            </>
          )}
      </div>
      <aside>
        <LeftOut refused={intake.refused} leftOut={intake.left_out} onAdd={editing && !asking ? (text) => setAdded({ text }) : null} />
        <details open={asking}>
          <summary>The job description</summary>
          <p className="pasted">{job.description}</p>
        </details>
      </aside>
    </div>
  )
}
