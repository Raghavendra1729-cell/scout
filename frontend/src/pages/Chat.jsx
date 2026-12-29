import { useEffect, useRef, useState } from 'react'
import * as api from '../api.js'
import { Button, Problem } from '../ui.jsx'

const show = (element) => element?.scrollIntoView?.({ block: 'nearest' })

/** The candidate's page. No name or login: the link itself is the key. */
export default function Chat({ token }) {
  const saved = `answer ${token}` // what is half typed, and for which question, survives a reload
  const [chat, setChat] = useState(null)
  const [answer, setAnswer] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('') // '', 'start', 'send' or 'person'
  const [leaving, setLeaving] = useState(false) // asked for a person, not yet confirmed
  const end = useRef(null)

  useEffect(() => {
    api.getChat(token).then((found) => {
      setChat(found)
      // Words typed for an earlier question were sent just before a reload: do not offer them again.
      const kept = JSON.parse(sessionStorage.getItem(saved) ?? 'null')
      if (kept && kept.to === found.messages.at(-1)?.id) setAnswer(kept.text)
    }).catch((problem) => setError(problem.message))
  }, [token])

  useEffect(() => {
    if (chat) sessionStorage.setItem(saved, JSON.stringify({ to: chat.messages.at(-1)?.id, text: answer }))
  }, [answer])

  // Keep the newest question in sight.
  useEffect(() => {
    if (chat?.messages.length > 1) end.current?.scrollIntoView?.({ block: 'end' })
  }, [chat?.messages.length])

  async function act(name, action) {
    setBusy(name)
    setError('')
    try {
      setChat(await action())
      if (name === 'send') setAnswer('')
      setLeaving(false)
    } catch (problem) {
      setError(problem.message) // the typed answer stays
      if (problem.status === 409) await api.getChat(token).then(setChat).catch(() => {})
    }
    setBusy('')
  }

  function send(event) {
    event.preventDefault()
    if (!answer.trim()) return setError('Write an answer first.')
    act('send', () => api.sendAnswer(token, answer, chat.messages.at(-1).id))
  }

  if (!chat) return error ? <Problem>{error}</Problem> : <p>Loading…</p>

  // It closes the chat for good, so it is asked twice.
  const person = leaving ? (
    <div className="panel" ref={show}>
      <p>This closes the chat. A person from the hiring team will get in touch instead.</p>
      <div className="buttons">
        <Button type="button" busy={busy === 'person'} onClick={() => act('person', () => api.askForPerson(token))}>Yes, ask for a person</Button>
        <button type="button" className="quiet" onClick={() => setLeaving(false)}>Keep chatting</button>
      </div>
    </div>
  ) : (
    <p>
      <button type="button" className="plain" disabled={!!busy} onClick={() => setLeaving(true)}>Ask for a person instead</button>
    </p>
  )

  return (
    <>
      <h1>Interview for {chat.job_title}</h1>

      {chat.status === 'invited' && (
        <>
          <p><strong>You are talking to an AI, not a person.</strong></p>
          <p>
            {chat.questions ? `There are ${chat.questions} questions` : 'There are a few questions'}, and sometimes a short follow-up.
            Answer in your own words.
          </p>
          <ul>
            <li>Your answers are saved word for word, with the time, and shown to the hiring team.</li>
            <li>They are sent to an AI model service to be read.</li>
            <li>A person decides who is hired. The AI does not.</li>
            <li>You can ask for a person instead, now or at any point.</li>
            <li>You can close this page and come back: it continues from where you stopped.</li>
          </ul>
          <Problem>{error}</Problem>
          <div className="buttons">
            <Button type="button" className="wide" busy={busy === 'start'} working="Starting…" onClick={() => act('start', () => api.startChat(token))}>Start</Button>
          </div>
          {person}
        </>
      )}

      {chat.messages.map((message) => (
        <div key={message.id} className={message.from === 'scout' ? 'bubble' : 'bubble mine'}>
          <span className="who">{message.from === 'scout' ? 'AI interviewer' : 'You'}</span>
          <span className="pasted">{message.text}</span>
        </div>
      ))}

      {chat.status === 'started' && (
        <form onSubmit={send}>
          {chat.question_number > 0 && <p className="hint">{`Question ${chat.question_number} of ${chat.questions}`}</p>}
          <label>
            Your answer
            <textarea rows="3" maxLength={2000} value={answer} onChange={(e) => setAnswer(e.target.value)} />
          </label>
          {answer.length >= 1800 && <p className="hint">{`${2000 - answer.length} characters left.`}</p>}
          <Problem>{error}</Problem>
          <div className="buttons">
            <Button busy={busy === 'send'} working="Sending…">Send</Button>
          </div>
          {person}
        </form>
      )}
      <div ref={end} />

      {chat.status === 'finished' && <p className="verdict met">That was the last question. Thank you. A person from the hiring team will read your answers. You can close this page.</p>}
      {chat.status === 'wants person' && <p className="verdict met">Understood. A person from the hiring team will get in touch. The chat is closed.</p>}
      {chat.status !== 'invited' && chat.status !== 'started' && <Problem>{error}</Problem>}
    </>
  )
}
