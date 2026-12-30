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
export function track({ status, chat, decisions = [], letter, next }) {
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
    const noChat = decision || /decision/.test(next ?? '') // a chat that was skipped is not what comes next
    const first = steps.find((step) => step.state === 'later' && !(noChat && step.title === 'Chat'))
    if (first) first.state = 'now'
  }
  return steps
}

/** The result in one line, in must-haves: { parts: [{ outcome, text }], rest }. What is not met and what is unclear are both said. */
export function verdict({ results, to_ask: toAsk = [] }) {
  const musts = results.filter((result) => result.kind === 'must')
  const total = musts.length
  if (!total) return { parts: [{ outcome: 'unclear', text: 'Nothing in the CV to check' }], rest: '' }
  const parts = [['not met', 'not-met'], ['unclear', 'unclear']].map(([outcome, css]) => (
    { outcome: css, text: `${musts.filter((result) => result.outcome === outcome).length} ${outcome}` })).filter(({ text }) => !text.startsWith('0'))
  if (parts.length) return { parts, rest: total === 1 ? 'of 1 must-have' : `of ${total} must-haves` }
  const all = total === 1 ? 'The must-have is met' : `All ${total} must-haves met`
  return { parts: [{ outcome: 'met', text: toAsk.length ? `${all} in the CV` : all }], rest: '' }
}

/** Whether a chat could still add something. When it is not the next step, inviting stays a choice. */
export const canInvite = ({ status, chat, decisions = [], results, to_ask: toAsk = [] }) =>
  status === 'done' && !chat && !decisions.length && (toAsk.length > 0 || results.some((result) => result.outcome === 'unclear'))

/** What a person should look at before deciding, most important first: { words, rules }. `rules` are places in the list. */
export function toCheck({ results = [], to_ask: toAsk = [] }) {
  const which = (is) => results.flatMap((result, i) => (is(result) ? [i] : []))
  const must = (outcome) => (r) => r.kind === 'must' && r.outcome === outcome && !r.conflict
  const unasked = toAsk.filter((item) => item.kind === 'must').length
  return [
    { words: 'The CV and the chat disagree.', rules: which((r) => r.conflict) },
    { words: 'A must-have is not met.', rules: which(must('not met')) },
    { words: 'The chat gives different details from the CV.', rules: which((r) => r.differs) },
    { words: 'A must-have is still unclear.', rules: which(must('unclear')) },
    { words: 'Only their word in the chat, not in the CV.', rules: which((r) => r.source === 'chat' && r.outcome === 'met') },
    { words: `${unasked} must-have${unasked === 1 ? ' was' : 's were'} never asked.`, rules: [], always: unasked > 0 },
  ].filter(({ rules, always }) => rules.length || always)
}
