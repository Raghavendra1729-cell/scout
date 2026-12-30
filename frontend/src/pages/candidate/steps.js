// What the page says about where this person is. The server decides the next step; this only words it.

/** The one main button: `run` does it at once, `place` leads to the part of the page where it is done. */
export function nextStep({ next, next_is_yours: yours }) {
  if (!next) return null
  if (!yours) return { text: next[0].toUpperCase() + next.slice(1) }
  const letter = /offer/.test(next) ? 'offer' : 'rejection'
  if (/paste/.test(next)) return { label: 'Paste the CV text', place: 'cv' }
  if (/check failed/.test(next)) return { label: 'Try the check again', working: 'Trying again…', run: 'retry' }
  if (/differ/.test(next)) return { label: 'Settle the difference', place: 'conflict' }
  if (/person/.test(next)) return { label: 'See who to contact', place: 'chat' }
  if (/assess/.test(next)) return { label: 'Read the chat answers', working: 'Reading the answers…', run: 'assess' }
  if (/invite/.test(next)) return { label: 'Invite to chat', working: 'Making the link…', run: 'invite' }
  if (/decision/.test(next)) return { label: 'Decide yes or no', place: 'decision' }
  if (/^draft/.test(next)) return { label: `Draft the ${letter}`, place: 'letter' }
  if (/^approve/.test(next)) return { label: `Approve the ${letter}`, place: 'letter' }
  return { label: `Send the ${letter}`, place: 'letter' }
}

/** The short track under the name. `title` is for a phone, `text` says how it went. */
export function track({ status, chat, decisions = [], letter }) {
  const checked = status === 'done'
  const [decision] = decisions
  const mine = decision && letter && !letter.out_of_date && letter.kind === (decision.choice === 'yes' ? 'offer' : 'rejection')
  const steps = [
    { title: 'CV', state: checked ? 'done' : 'now',
      text: checked ? 'CV checked' : { 'needs text': 'CV not readable', failed: 'CV check failed' }[status] ?? 'Checking the CV' },
    { title: 'Chat', state: chat?.status === 'assessed' ? 'done' : chat && !decision ? 'now' : 'later',
      text: chat ? { invited: 'Invited to chat', started: 'Chat started', finished: 'Chat to read', assessed: 'Chat done', 'wants person': 'Asked for a person' }[chat.status]
        : decision ? 'No chat' : 'Chat' },
    { title: 'Decision', state: decision ? 'done' : 'later', text: decision ? `Decided ${decision.choice}` : 'Decision' },
    { title: 'Letter', state: mine && letter.sent_by ? 'done' : decision ? 'now' : 'later',
      text: mine ? (letter.sent_by ? 'Letter sent' : letter.approved_by ? 'Letter approved' : 'Letter drafted') : 'Letter' },
  ]
  if (!steps.some((step) => step.state === 'now')) {
    const first = steps.find((step) => step.state === 'later' && step.text !== 'No chat')
    if (first) first.state = 'now'
  }
  return steps
}

/** The result in one line, in must-haves. "CV" is said while something is still to be asked. */
export function verdict({ results, to_ask: toAsk = [] }) {
  const musts = results.filter((result) => result.kind === 'must')
  const count = (outcome) => musts.filter((result) => result.outcome === outcome).length
  const of = (number) => (musts.length === 1 ? 'The must-have is' : number === musts.length ? `All ${number} must-haves` : `${number} of ${musts.length} must-haves`)
  if (!musts.length) return { outcome: 'unclear', text: 'Nothing in the CV to check' }
  if (musts.length > 1 && count('not met') === musts.length) return { outcome: 'not-met', text: `None of the ${musts.length} must-haves met` }
  if (count('not met')) return { outcome: 'not-met', text: `${of(count('not met'))} not met` }
  if (count('unclear')) return { outcome: 'unclear', text: `${of(count('unclear'))} unclear` }
  return { outcome: 'met', text: toAsk.length ? `${of(musts.length)} met in the CV` : `${of(musts.length)} met` }
}
