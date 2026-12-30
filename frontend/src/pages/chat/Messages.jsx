/** What was said so far. While an answer is being read, it is shown at once with a typing sign below it. */
export default function Messages({ messages, sending }) {
  return (
    <>
      {messages.map((message) => (
        <div key={message.id} className={message.from === 'scout' ? 'bubble' : 'bubble mine'}>
          <span className="unseen">{message.from === 'scout' ? 'AI interviewer:' : 'You:'}</span>
          <span className="pasted">{message.text}</span>
        </div>
      ))}
      {sending !== null && (
        <>
          <div className="bubble mine"><span className="pasted">{sending}</span></div>
          <div className="bubble typing" role="status"><span className="unseen">The AI is reading your answer</span><i /><i /><i /></div>
        </>
      )}
    </>
  )
}
