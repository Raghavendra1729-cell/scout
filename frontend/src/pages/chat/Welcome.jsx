/** Read before anything is asked. Pressing Start is the candidate's agreement to this. */
export default function Welcome({ questions }) {
  return (
    <div className="paper welcome">
      <h2>You are talking to an AI, not a person</h2>
      <p>
        {questions ? `There ${questions === 1 ? 'is 1 question' : `are ${questions} questions`}` : 'There are a few questions'}, and sometimes a short follow-up.
        Answer in your own words, in any language you like.
      </p>
      <ul>
        <li><strong>A person decides who is hired.</strong> The AI does not.</li>
        <li>Your answers are saved word for word, with the time, and shown to the hiring team.</li>
        <li>They are sent to an AI model service to be read.</li>
        <li>You can ask for a person instead, now or at any point.</li>
        <li>You can close this page and come back. It continues from where you stopped.</li>
      </ul>
    </div>
  )
}
