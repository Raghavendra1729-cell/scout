import { useEffect, useRef, useState } from 'react'
import * as api from '../api.js'
import DemoNotice from '../DemoNotice.jsx'
import { Button, Problem } from '../ui.jsx'
import AnswerBox from './chat/AnswerBox.jsx'
import AskForPerson from './chat/AskForPerson.jsx'
import Messages from './chat/Messages.jsx'
import Welcome from './chat/Welcome.jsx'

const CLOSED = {
  finished: ['That was the last question. Thank you.', 'A person from the hiring team will read your answers. You can close this page.'],
  'wants person': ['The chat is closed.', 'Understood. A person from the hiring team will get in touch.'],
}

function Head({ chat }) {
  const { question_number: number, questions } = chat
  return (
    <header>
      <DemoNotice />
      <div className="chat-head">
        <h1>Interview for {chat.job_title}</h1>
        {chat.status === 'started' && <p>You are talking to an AI</p>}
      </div>
      {chat.status === 'started' && number > 0 && (
        <div className="chat-progress">
          <p>{`Question ${number} of ${questions}`}</p>
          <div aria-hidden="true">{Array.from({ length: questions }, (_, i) => <span key={i} className={i < number ? 'on' : undefined} />)}</div>
        </div>
      )}
    </header>
  )
}

/** The candidate's page. No name or login: the link itself is the key. */
export default function Chat({ token }) {
  const saved = `answer ${token}` // what is half typed, and for which question, survives a reload
  const [chat, setChat] = useState(null)
  const [answer, setAnswer] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('') // '', 'start', 'send' or 'person'
  const [leaving, setLeaving] = useState(false) // asked for a person, not yet confirmed
  const end = useRef(null)
  const last = chat?.messages.at(-1)?.id

  useEffect(() => {
    api.getChat(token).then((found) => {
      setChat(found)
      // Words typed for an earlier question were sent just before a reload: do not offer them again.
      const kept = JSON.parse(sessionStorage.getItem(saved) ?? 'null')
      if (kept && kept.to === found.messages.at(-1)?.id) setAnswer(kept.text)
    }).catch((problem) => setError(problem.message))
  }, [token])

  useEffect(() => {
    if (chat) sessionStorage.setItem(saved, JSON.stringify({ to: last, text: answer }))
  }, [answer])

  // Keep the newest words in sight.
  useEffect(() => {
    if (chat?.messages.length > 1 || busy === 'send') end.current?.scrollIntoView?.({ block: 'end' })
  }, [chat?.messages.length, busy])

  useEffect(() => { if (chat?.offer_person) setLeaving(true) }, [last]) // they wrote that they want a person

  async function act(name, action) {
    setBusy(name)
    setError('')
    try {
      const now = await action()
      setChat(now)
      if (name === 'send') setAnswer('')
      setLeaving(!!now.offer_person && now.status === 'started')
    } catch (problem) {
      setError(problem.message) // the typed answer stays
      if (problem.status === 409) await catchUp()
    }
    setBusy('')
  }

  /** The chat moved on. An answer that was saved before the connection dropped must not be sent again for the next question. */
  async function catchUp() {
    const found = await api.getChat(token).catch(() => null)
    if (!found) return
    setChat(found)
    if (found.messages.some((message) => message.from === 'candidate' && message.text === answer.trim())) setAnswer('')
  }

  function send() {
    if (!answer.trim()) return setError('Write an answer first.')
    act('send', () => api.sendAnswer(token, answer, last))
  }

  if (!chat) return <main className="public-plain">{error ? <Problem>{error}</Problem> : <p>Loading…</p>}</main>

  const askForPerson = <button type="button" className="plain" disabled={!!busy} onClick={() => setLeaving(true)}>Ask for a person instead</button>
  const confirm = leaving && (
    <AskForPerson busy={busy === 'person'} onYes={() => act('person', () => api.askForPerson(token))} onNo={() => setLeaving(false)} />
  )
  const closed = CLOSED[chat.status]

  return (
    <main className="chat">
      <Head chat={chat} />
      <div className="chat-scroll">
        {chat.status === 'invited' ? <Welcome questions={chat.questions} /> : <Messages messages={chat.messages} sending={busy === 'send' ? answer : null} />}
        <div ref={end} />
      </div>
      <footer>
        {closed ? <div role="status"><h2>{closed[0]}</h2><p>{closed[1]}</p></div> : confirm || (chat.status === 'invited' ? (
          <Button type="button" className="wide" busy={busy === 'start'} working="Starting…" onClick={() => act('start', () => api.startChat(token))}>Start</Button>
        ) : <AnswerBox answer={answer} sending={busy === 'send'} onChange={setAnswer} onSend={send} />)}
        <Problem>{error}</Problem>
        {!closed && !leaving && askForPerson}
      </footer>
    </main>
  )
}
