import { Button } from '../../ui.jsx'

const MOST = 2000

export default function AnswerBox({ answer, sending, onChange, onSend }) {
  return (
    <form className="answer-box" onSubmit={(e) => { e.preventDefault(); onSend() }}>
      <textarea aria-label="Your answer" placeholder="Write your answer" rows="2" maxLength={MOST} disabled={sending}
        value={sending ? '' : answer} onChange={(e) => onChange(e.target.value)} />
      <Button busy={sending} working="Sending…">Send</Button>
      {answer.length >= MOST - 200 && <p className="hint">{`${MOST - answer.length} characters left.`}</p>}
    </form>
  )
}
