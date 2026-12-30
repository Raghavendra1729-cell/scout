import { useEffect, useMemo, useRef } from 'react'
import { Action, Copy } from '../../ui.jsx'
import { Marked, Notes } from './Marked.jsx'
import { cut, marksIn } from './marks.js'

const STATE = {
  invited: 'Invited. They have not started yet.',
  started: 'They have started and not finished.',
  finished: 'They have finished. The answers have not been read yet.',
  'wants person': 'They asked for a person instead of the AI. Please contact them.',
}

function Link({ chat, sample, contact }) {
  if (sample) {
    return (
      <div className="note">
        <p>This is the sample job, so you can answer as the candidate. It opens in a new tab. Reload this page when you finish.</p>
        <a href={chat.path} target="_blank" rel="noreferrer">Try the chat as this candidate</a>
      </div>
    )
  }
  const link = window.location.origin + chat.path
  return (
    <div className="note">
      <p>Send this private link to the candidate. Scout does not send it for you{!contact && ', and keeps their email hidden: it is on the CV you uploaded'}.</p>
      <p className="link-text">{link}</p>
      <Copy text={link}>Copy chat link</Copy>
    </div>
  )
}

/** The chat tab: the link to send, then what was said, with the proof lines marked. */
export default function Conversation({ candidate, active, stroke, inviting, onPick, onInvite }) {
  const { chat, results, applied_contact: contact, decisions = [] } = candidate
  const box = useRef(null)
  const messages = useMemo(() => {
    const placed = new Set() // a line is marked once, in the first answer that has it
    return (chat?.messages ?? []).map((message) => {
      const marks = message.from === 'scout' ? [] : marksIn(message.text, results, 'chat', message.id).filter((mark) => !placed.has(mark.rule))
      marks.forEach((mark) => placed.add(mark.rule))
      return { ...message, marks, lines: cut(message.text, marks) }
    })
  }, [chat, results])

  useEffect(() => {
    if (!stroke) return
    box.current?.querySelector(`mark[data-rules~="${stroke.rule}"]`)?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
  }, [stroke])

  // At the top there is an invite button for as long as it helps, so it is not repeated here. After a decision there is none.
  const again = !decisions.length && (!chat || ['assessed', 'wants person'].includes(chat.status)) && !inviting && (
    <Action className="quiet" working="Making the link…" run={onInvite}>{chat ? 'Invite again, new questions only' : 'Invite to chat'}</Action>
  )

  return (
    <div className="paper chat-paper" ref={box}>
      {!chat && (
        <>
          <h2>{decisions.length ? 'There was no chat' : 'No chat yet'}</h2>
          <p>{decisions.length > 0 && 'The decision was made without one. '}Scout asks your approved questions by chat, and marks the answers here in the candidate's own words. You send them the link.</p>
        </>
      )}
      {chat && STATE[chat.status] && <p><strong>{STATE[chat.status]}</strong></p>}
      {contact && (!chat || chat.status !== 'assessed') && <p>Contact: {contact}</p>}
      {chat?.warning && <p className="note">{chat.warning}</p>}
      {chat && ['invited', 'started'].includes(chat.status) && <Link chat={chat} sample={candidate.is_sample} contact={contact} />}
      {messages.map((message, i) => (
        <div key={i} className={message.from === 'scout' ? 'said scout' : 'said'}>
          <p className="said-who">{message.from === 'scout' ? 'Scout' : candidate.name || 'Candidate'}</p>
          <div className="said-words">
            {message.lines.map((line, at) => <p key={at}><Marked pieces={line.pieces} active={active} stroke={stroke} onPick={onPick} /></p>)}
            {message.reason && <p className="hint">Asked because: {message.reason}</p>}
          </div>
          {message.marks.length > 0 && <Notes marks={message.marks} active={active} onPick={onPick} />}
        </div>
      ))}
      {again}
    </div>
  )
}
