import { Button } from '../../ui.jsx'

/** It closes the chat for good, so it is asked twice. */
export default function AskForPerson({ busy, onYes, onNo }) {
  return (
    <div className="ask-person">
      <p>This closes the chat. A person from the hiring team will get in touch instead.</p>
      <div className="buttons">
        <Button type="button" busy={busy} onClick={onYes}>Yes, ask for a person</Button>
        <button type="button" className="quiet" disabled={busy} onClick={onNo}>Keep chatting</button>
      </div>
    </div>
  )
}
