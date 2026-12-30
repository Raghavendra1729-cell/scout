import { useEffect, useState } from 'react'
import * as api from '../../api.js'
import { Button, Problem } from '../../ui.jsx'
import RuleRow from './RuleRow.jsx'

const MOST = 30
export const BLANK = { kind: 'must', text: '', question: '', ask: false }

/** One line per rule. Pressing a line opens it, to change its words and its question. */
export default function RuleEditor({ id, start, latest, drafted, added, onSaved, onApproved, onClose }) {
  const [rules, setRules] = useState(start)
  const [open, setOpen] = useState(start[0].text ? null : 0)
  const [refused, setRefused] = useState([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState('')

  function add(rule) {
    setRules([...rules, rule])
    setOpen(rules.length)
    setNotice('')
  }
  useEffect(() => { if (added) add({ ...BLANK, text: added.text }) }, [added])

  const change = (index, part) => {
    setRules(rules.map((rule, i) => (i === index ? { ...rule, ...part } : rule)))
    setNotice('')
  }
  const remove = (index) => {
    setRules(rules.filter((_, i) => i !== index))
    setOpen(null)
    setNotice('')
  }
  const filled = rules.filter((rule) => rule.text.trim())
    .map(({ kind, text, question, ask }) => ({ kind, text, question: question ?? '', ask: !!ask }))

  async function act(name, action) {
    setBusy(name)
    setError('')
    setNotice('')
    setRefused([])
    try {
      await action()
    } catch (problem) {
      setError(problem.message) // what was typed stays on screen
      setRefused(problem.refused ?? [])
    }
    setBusy('')
  }
  const approve = (event) => {
    event.preventDefault()
    act('approve', async () => {
      await api.approveRules(id, filled, latest?.number ?? 0)
      await onApproved()
    })
  }
  const save = () => act('save', async () => {
    await api.saveRules(id, filled)
    await onSaved() // so that reopening the editor shows this draft
    setNotice('Draft saved. It is not approved yet.')
  })
  const why = (rule) => refused.find((item) => [rule.text.trim(), rule.question?.trim()].includes(item.text))?.why

  return (
    <form className="rule-editor" onSubmit={approve}>
      <h2>{latest ? 'Change the rules' : drafted ? 'Check the rules Scout drafted' : 'Write the rules'}</h2>
      <p className="hint">Every CV is checked against these. Press a rule to change its words or its interview question.{latest && ' If you change the words of a rule, what people said about it in a chat no longer counts.'}</p>
      <ol className="rule-edit">
        {rules.map((rule, index) => (
          <RuleRow key={index} number={index + 1} rule={rule} open={open === index} why={why(rule)}
            onOpen={() => setOpen(open === index ? null : index)} onChange={(part) => change(index, part)} onRemove={() => remove(index)} />
        ))}
      </ol>
      {rules.length < MOST && <button type="button" className="quiet" onClick={() => add(BLANK)}>Add a rule</button>}
      <div className="bar">
        <Problem>{error}</Problem>
        {refused.filter((item) => !rules.some((rule) => why(rule) === item.why)).map((item) => <p key={item.text}><q>{item.text}</q> {item.why}</p>)}
        <div className="bar-row">
          <p role="status">{notice || (latest ? `Approving makes version ${latest.number + 1} and checks every CV against it. Version ${latest.number} is kept.`
            : 'Nothing is checked until you approve.')}</p>
          <div className="buttons">
            {onClose && <button type="button" className="quiet" disabled={!!busy} onClick={onClose}>Close</button>}
            <Button type="button" className="quiet" busy={busy === 'save'} working="Saving…" disabled={!!busy} onClick={save}>Save draft</Button>
            <Button busy={busy === 'approve'} working="Checking the wording…" disabled={!!busy}>Approve rules</Button>
          </div>
        </div>
      </div>
    </form>
  )
}
