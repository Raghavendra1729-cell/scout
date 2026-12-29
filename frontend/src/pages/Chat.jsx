import { useEffect, useState } from 'react'
import * as api from '../api.js'

/** The candidate's page. No name or login: the link itself is the key. */
export default function Chat({ token }) {
  const [chat, setChat] = useState(null)
  const [answer, setAnswer] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.getChat(token).then(setChat).catch((problem) => setError(problem.message))
  }, [token])

  async function act(action) {
    setBusy(true)
    setError('')
    try {
      setChat(await action())
      setAnswer('')
    } catch (problem) {
      setError(problem.message) // the typed answer stays
      if (problem.status === 409) await api.getChat(token).then(setChat).catch(() => {})
    }
    setBusy(false)
  }

  function send(event) {
    event.preventDefault()
    if (!answer.trim()) return setError('Write an answer first.')
    act(() => api.sendAnswer(token, answer, chat.messages.at(-1).id))
  }

  if (!chat) return error ? <p role="alert">{error}</p> : <p>Loading…</p>

  const person = (
    <button type="button" className="quiet" disabled={busy} onClick={() => act(() => api.askForPerson(token))}>
      Ask for a person instead
    </button>
  )

  return (
    <>
      <h1>Interview for {chat.job_title}</h1>

      {chat.status === 'invited' && (
        <section>
          <p><strong>You are talking to an AI, not a person.</strong></p>
          <ul>
            <li>Your answers are saved word for word, with the time, and shown to the hiring team.</li>
            <li>They are sent to an AI model service to be read.</li>
            <li>A person decides who is hired. The AI does not.</li>
            <li>You can ask for a person instead, now or at any point.</li>
            <li>You can close this page and come back: it continues from where you stopped.</li>
          </ul>
          <button disabled={busy} onClick={() => act(() => api.startChat(token))}>Start</button>{' '}
          {person}
        </section>
      )}

      {chat.messages.map((message) => (
        <p key={message.id} className={message.from === 'scout' ? 'box' : 'box mine'}>
          <span className="hint">{message.from === 'scout' ? 'AI interviewer' : 'You'}</span>
          <br />
          <span className="pasted">{message.text}</span>
        </p>
      ))}

      {chat.status === 'started' && (
        <form onSubmit={send}>
          <label>
            Your answer
            <textarea rows="3" maxLength={2000} value={answer} onChange={(e) => setAnswer(e.target.value)} />
          </label>
          <button disabled={busy}>{busy ? 'Sending…' : 'Send'}</button>{' '}
          {person}
        </form>
      )}

      {chat.status === 'finished' && <p className="next">That was the last question. Thank you. A person from the hiring team will read your answers.</p>}
      {chat.status === 'wants person' && <p className="next">Understood. A person from the hiring team will get in touch. The chat is closed.</p>}
      {error && <p role="alert">{error}</p>}
    </>
  )
}
