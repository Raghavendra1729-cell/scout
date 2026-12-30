import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { fakeServer } from '../test/server.js'
import Candidate from './Candidate.jsx'

const done = {
  id: 9, job_id: 7, job_title: 'Sales', name: 'Meera Nair', file_name: 'meera.pdf', status: 'done', error: null,
  version: 1, latest_version: 1, warnings: [], hidden_text: '[NAME_1]\nClosed 118% of target\nNo CRM used',
  cv_text: 'Meera Nair\nClosed 118% of target\nNo CRM used', model: 'm',
  results: [
    { source: 'cv', kind: 'must', rule: 'Met a target', outcome: 'met', reason: 'Above target.', quote: 'Closed 118% of target', flag: null },
    { source: 'cv', kind: 'must', rule: 'Used a CRM', outcome: 'not met', reason: 'Says none.', quote: 'No CRM used', flag: null },
    { source: 'cv', kind: 'good', rule: 'Coached others', outcome: 'unclear', reason: 'Nothing said.', quote: null,
      flag: 'The AI answered "met" but its proof is not in the CV, so this is unclear.' },
  ],
}

// The rules are a list of buttons, and the open one shows its reason. Returns the rule's row.
const rule = (name) => screen.findByRole('button', { name: new RegExp(`^\\d+ ?${name}`) })
async function openRule(name) {
  const button = await rule(name)
  if (button.getAttribute('aria-expanded') === 'false') fireEvent.click(button)
  return (await rule(name)).closest('li')
}
const tab = async (name) => fireEvent.click(await screen.findByRole('tab', { name }))

test('each rule shows its outcome and reason, with its line marked in the CV', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, done] })
  render(<Candidate id={9} />)

  expect(await screen.findByRole('heading', { name: 'Meera Nair' })).toBeTruthy()
  expect((await rule('Used a CRM')).getAttribute('aria-expanded')).toBe('true') // what is not met is read first
  expect((await rule('Used a CRM')).textContent).toContain('Not met')
  expect((await openRule('Met a target')).textContent).toContain('Above target.')
  const mark = screen.getByText('Closed 118% of target')
  expect(mark.tagName).toBe('MARK')
  expect(mark.className).toContain('met')
  expect(mark.className).toContain('active')
  expect((await openRule('Coached others')).textContent).toContain('its proof is not in the CV')
  expect((await rule('Coached others')).textContent).toContain('Unclear')

  fireEvent.click(screen.getByRole('button', { name: 'Show what the AI saw' }))
  expect(screen.getByText('name hidden')).toBeTruthy()
})

test('clicking a marked line opens its rule', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, done] })
  render(<Candidate id={9} />)

  fireEvent.click(await screen.findByText('Closed 118% of target'))
  expect((await rule('Met a target')).getAttribute('aria-expanded')).toBe('true')
  fireEvent.click(screen.getByRole('button', { name: 'Rule 2: Not met. Open it.' })) // the same by keyboard
  expect((await rule('Used a CRM')).getAttribute('aria-expanded')).toBe('true')
})

test('an unreadable CV says so and shows no result', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, name: null, status: 'needs text', error: 'It may be a scan.', results: [], hidden_text: null }] })
  render(<Candidate id={9} />)

  expect(await screen.findByText(/This CV could not be read/)).toBeTruthy()
  expect(screen.getByText(/It may be a scan/)).toBeTruthy()
  expect(screen.queryByRole('heading', { name: /Must have/ })).toBeNull()
})

test('a failed check can be retried and is not held against the person', async () => {
  let candidate = { ...done, status: 'failed', error: 'The AI service did not answer.', results: [], next: 'the check failed, try again', next_is_yours: true }
  const calls = fakeServer({
    'GET /api/candidates/9': () => [200, candidate],
    'POST /api/candidates/9/check': () => {
      candidate = done
      return [200, {}]
    },
  })
  render(<Candidate id={9} />)

  expect(await screen.findByText(/says nothing about the candidate/)).toBeTruthy()
  expect(screen.queryByRole('heading', { name: /Must have/ })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Try the check again' }))

  expect(await screen.findByRole('heading', { name: /Must have/ })).toBeTruthy()
  expect(calls.some((c) => c.key === 'POST /api/candidates/9/check')).toBe(true)
})

test('warnings and an older rule version are pointed out', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, latest_version: 2, warnings: ['This CV contains instructions aimed at an AI.'] }] })
  render(<Candidate id={9} />)

  expect(await screen.findByText(/instructions aimed at an AI/)).toBeTruthy()
  expect(screen.getByText(/rules are now version 2/)).toBeTruthy()
})

test('interview-only rules are listed as still to be asked', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, to_ask: [{ kind: 'must', rule: 'Works until 2 am', question: 'Can you?' }] }] })
  render(<Candidate id={9} />)

  expect(await screen.findByRole('heading', { name: 'To ask in the chat' })).toBeTruthy()
  expect(screen.getByText('Works until 2 am')).toBeTruthy()
})

test('text can be pasted for a CV that could not be read', async () => {
  let candidate = { ...done, name: null, status: 'needs text', error: 'It may be a scan.', results: [], hidden_text: null }
  const calls = fakeServer({
    'GET /api/candidates/9': () => [200, candidate],
    'PUT /api/candidates/9/text': () => {
      candidate = { ...done, status: 'waiting', results: [] }
      return [200, {}]
    },
  })
  render(<Candidate id={9} />)

  fireEvent.change(await screen.findByLabelText('Text of the CV'), { target: { value: 'Meera Nair, sales' } })
  fireEvent.click(screen.getByRole('button', { name: 'Check this text' }))

  expect(await screen.findByText(/Waiting to be checked/)).toBeTruthy()
  expect(calls.find((c) => c.key === 'PUT /api/candidates/9/text').body).toEqual({ text: 'Meera Nair, sales' })

  candidate = done
  expect(await screen.findByRole('heading', { name: /Must have/ }, { timeout: 4000 })).toBeTruthy()
})

const decision = { choice: 'no', reason: 'No software sales.', decided_by: 'Asha', decided_at: '2026-12-30T10:00:00Z', version: 1 }

test('the manager decides, but not without a reason', async () => {
  let candidate = { ...done, seen: '4-9', decisions: [], history: [] }
  const calls = fakeServer({
    'GET /api/candidates/9': () => [200, candidate],
    'POST /api/candidates/9/decision': () => {
      candidate = { ...done, decisions: [decision], history: [] }
      return [201, {}]
    },
  })
  render(<Candidate id={9} />)

  fireEvent.click(await screen.findByRole('button', { name: 'No' }))
  fireEvent.click(screen.getByRole('button', { name: 'Save no' }))
  expect(await screen.findByText('Write the reason for your decision.')).toBeTruthy()
  expect(calls.some((c) => c.key.startsWith('POST'))).toBe(false)

  fireEvent.change(screen.getByLabelText(/^Why no\?/), { target: { value: 'No software sales.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save no' }))

  expect(await screen.findByText(/No, decided by Asha/)).toBeTruthy()
  expect(calls.find((c) => c.key === 'POST /api/candidates/9/decision').body).toEqual({ choice: 'no', reason: 'No software sales.', seen: '4-9', keep: false })
})

test('an old decision stays visible and the history is in order', async () => {
  const history = [
    { actor: 'Asha', action: 'rules approved', why: null, at: '2026-12-30T09:00:00Z', version: 1 },
    { actor: 'Scout', action: 'cv checked', why: null, at: '2026-12-30T09:05:00Z', version: 1, results: [done.results[0]] },
    { actor: 'Asha', action: 'decided', why: 'No software sales.', at: '2026-12-30T10:00:00Z', version: 1, choice: 'no' },
  ]
  fakeServer({ 'GET /api/candidates/9': [200, {
    ...done, latest_version: 2, history,
    decisions: [{ ...decision, choice: 'yes', reason: 'Spoke to the referee.' }, decision],
  }] })
  render(<Candidate id={9} />)

  expect(await screen.findByText(/Yes, decided by Asha/)).toBeTruthy()
  expect(screen.getByText(/The rules have changed since/)).toBeTruthy()
  await tab('History')
  const entries = [...screen.getByRole('list', { name: 'History' }).children].map((li) => li.textContent)
  expect(entries[0]).toContain('Asha approved rules version 1')
  expect(entries[1]).toContain('Scout checked the CV against rules version 1')
  expect(entries[1]).toContain('Above target.')
  expect(entries[2]).toContain('Asha decided no')
  expect(entries[2]).toContain('No software sales.')
})

test('an unfair reason is pointed out, and the manager can change it or keep it', async () => {
  let candidate = { ...done, seen: '4-9', decisions: [], history: [] }
  const calls = fakeServer({
    'GET /api/candidates/9': () => [200, candidate],
    'POST /api/candidates/9/decision': (body) => {
      if (!body.keep) return [200, { warning: 'It judges age.' }]
      candidate = { ...candidate, decisions: [{ ...decision, reason: 'Too old.' }] }
      return [201, {}]
    },
  })
  render(<Candidate id={9} />)

  fireEvent.click(await screen.findByRole('button', { name: 'No' }))
  fireEvent.change(screen.getByLabelText(/^Why no\?/), { target: { value: 'Too old.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save no' }))

  expect(await screen.findByText(/It judges age/)).toBeTruthy()
  expect(screen.getByLabelText(/^Why no\?/).value).toBe('Too old.')
  fireEvent.click(screen.getByRole('button', { name: 'Keep this reason and save' }))

  expect(await screen.findByText(/No, decided by Asha/)).toBeTruthy()
  expect(calls.filter((c) => c.key.startsWith('POST')).map((c) => c.body.keep)).toEqual([false, true])
})

test('a kept result says which version it was checked for', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, version: 2, latest_version: 2,
    results: [{ ...done.results[0], kept_from: 1 }] }] })
  render(<Candidate id={9} />)

  expect(await screen.findByText(/Kept from the check for rules version 1: the wording of the rule did not change/)).toBeTruthy()
})

test('on a real job the manager gets the private link to send, not to open', async () => {
  let candidate = { ...done, seen: '4-9', chat: null }
  fakeServer({
    'GET /api/candidates/9': () => [200, candidate],
    'POST /api/candidates/9/invite': () => {
      candidate = { ...candidate, chat: { status: 'invited', warning: null, path: '/chat/abc', messages: [] } }
      return [201, { path: '/chat/abc' }]
    },
  })
  render(<Candidate id={9} />)

  await tab('Chat')
  fireEvent.click(await screen.findByRole('button', { name: 'Invite to chat' }))

  expect(await screen.findByText(/\/chat\/abc/)).toBeTruthy()
  expect(screen.queryByRole('link', { name: /\/chat\/abc/ })).toBeNull()
  expect(screen.queryByRole('link', { name: 'Try the chat as this candidate' })).toBeNull()
})

const conflict = {
  rule_id: 11, kind: 'must', rule: 'Met a target', outcome: 'unclear', source: 'chat', conflict: true,
  reason: 'The CV and the chat say different things.', quote: null, flag: null,
  cv: { outcome: 'met', reason: 'Above target.', quote: 'Closed 118% of target', flag: null },
  chat: { outcome: 'not met', reason: 'Denies it.', quote: 'I never had a target.', flag: null },
}

test('what was said in chat is marked, and a conflict shows both and can be settled', async () => {
  let candidate = {
    ...done, seen: '4-9',
    results: [conflict, { ...done.results[1], rule_id: 12, source: 'chat', quote: 'I used HubSpot.', outcome: 'met', cv: null, chat: null }],
    chat: { status: 'assessed', warning: 'The candidate wrote instructions aimed at an AI.', path: '/chat/abc', messages: [
      { from: 'scout', text: 'Which CRM?', reason: null }, { from: 'candidate', text: 'I used HubSpot.', reason: null },
      { from: 'scout', text: 'For how long?', reason: 'No length of time given.' }] },
  }
  const calls = fakeServer({
    'GET /api/candidates/9': () => [200, candidate],
    'POST /api/candidates/9/resolve': () => {
      candidate = { ...candidate, results: [{ ...conflict, conflict: false, outcome: 'met', source: 'manager', reason: 'Checked by phone.' }] }
      return [201, {}]
    },
  })
  render(<Candidate id={9} />)

  const first = (await openRule('Met a target')).textContent // open already: a conflict comes first
  expect(first).toContain('In the CV')
  expect(first).toContain('Closed 118% of target')
  expect(first).toContain('In the chat')
  expect(first).toContain('I never had a target.')
  const second = await openRule('Used a CRM')
  expect(second.textContent).toContain('I used HubSpot.')
  fireEvent.click(within(second).getByRole('button', { name: 'In the chat' }))
  expect(screen.getByText('I used HubSpot.', { selector: 'mark' })).toBeTruthy()
  expect(screen.getByText(/instructions aimed at an AI/)).toBeTruthy()
  expect(screen.getByText(/No length of time given/)).toBeTruthy()

  await openRule('Met a target')
  fireEvent.click(screen.getByLabelText('It is met'))
  fireEvent.change(screen.getByLabelText('Why'), { target: { value: 'Checked by phone.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Settle it' }))

  expect(await screen.findByText(/Settled by the manager/)).toBeTruthy()
  expect(calls.find((c) => c.key === 'POST /api/candidates/9/resolve').body).toEqual(
    { rule_id: 11, outcome: 'met', reason: 'Checked by phone.', seen: '4-9' })
})

test('after a yes the manager types the terms, then approves and marks the offer as sent', async () => {
  const offer = { id: 3, kind: 'offer', text: 'Dear Meera, salary 30000', approved_by: null, sent_by: null, out_of_date: false }
  let candidate = { ...done, seen: '4-9', decisions: [{ ...decision, choice: 'yes' }], history: [], letter: null }
  const set = (part) => () => { candidate = { ...candidate, letter: { ...offer, ...part } }; return [200, {}] }
  const calls = fakeServer({
    'GET /api/candidates/9': () => [200, candidate],
    'POST /api/candidates/9/letter': set({}),
    'PUT /api/letters/3': set({ text: 'Dear Meera, new words' }),
    'POST /api/letters/3/approve': set({ text: 'Dear Meera, new words', approved_by: 'Asha' }),
    'POST /api/letters/3/sent': set({ approved_by: 'Asha', sent_by: 'Asha' }),
  })
  render(<Candidate id={9} />)

  await tab('Letter')
  fireEvent.change(await screen.findByLabelText('Salary'), { target: { value: '30000' } })
  fireEvent.change(screen.getByLabelText('Company name'), { target: { value: 'Lake View Foods' } })
  fireEvent.click(screen.getByRole('button', { name: 'Draft the offer' }))
  fireEvent.change(await screen.findByRole('textbox', { name: 'Letter' }), { target: { value: 'Dear Meera, new words' } })
  fireEvent.click(screen.getByRole('button', { name: 'Approve the offer' }))
  fireEvent.click(await screen.findByRole('button', { name: 'I have sent it' }))

  expect(await screen.findByText(/Marked as sent by Asha/)).toBeTruthy()
  expect(calls.find((c) => c.key === 'POST /api/candidates/9/letter').body).toEqual({ company: 'Lake View Foods', salary: '30000', start_date: '', terms: '' })
  expect(calls.find((c) => c.key === 'PUT /api/letters/3').body).toEqual({ text: 'Dear Meera, new words' })
})

test('on the sample job the manager can try the chat as the candidate', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, is_sample: true,
    chat: { status: 'invited', warning: null, path: '/chat/abc', messages: [] } }] })
  render(<Candidate id={9} />)

  await tab('Chat')
  expect((await screen.findByRole('link', { name: 'Try the chat as this candidate' })).getAttribute('href')).toBe('/chat/abc')
})

test('asking why shows the answer and the record entries it rests on', async () => {
  const calls = fakeServer({
    'GET /api/candidates/9': [200, done],
    'POST /api/candidates/9/ask': [200, { recorded: true, answer: 'Decided no for experience.', entries: [{ number: 4, text: 'Asha decided no' }] }],
  })
  render(<Candidate id={9} />)

  fireEvent.click(await screen.findByRole('button', { name: 'Ask why' }))
  expect(screen.getByRole('button', { name: 'Which rules are not proven, and why?' })).toBeTruthy()
  fireEvent.change(await screen.findByLabelText('Your question'), { target: { value: 'Why not?' } })
  fireEvent.click(screen.getByRole('button', { name: 'Ask' }))

  expect(await screen.findByText('Decided no for experience.')).toBeTruthy()
  expect(screen.getByText('Asha decided no')).toBeTruthy()
  expect(screen.queryByText(/Entry 4/)).toBeNull() // the numbers match nothing else on the page
  expect(calls.find((c) => c.key === 'POST /api/candidates/9/ask').body).toEqual({ question: 'Why not?' })
})

test('both met with different details stays met, with a small note and the chat line', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, results: [{
    ...done.results[0], source: 'cv', conflict: false, differs: true,
    chat: { outcome: 'met', reason: 'Gives a longer period.', quote: 'Three and a half years there.', flag: null },
  }] }] })
  render(<Candidate id={9} />)

  const row = (await openRule('Met a target')).textContent
  expect(row).toContain('Met')
  expect(row).toContain('The chat gives different details:')
  expect(row).toContain('Three and a half years there.')
  expect(screen.getByText('Checked it? Settle it here').closest('details').open).toBe(false) // a choice, not a task
})

test('a decision made on older rules says so at the top, next to the decision', async () => {
  const decided = { choice: 'no', reason: 'No certificate.', version: 1, decided_by: 'Asha', decided_at: '2026-12-30T10:00:00Z' }
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, version: 2, latest_version: 2, group: 'met', good_total: 0, decisions: [decided] }] })
  render(<Candidate id={9} />)

  expect((await screen.findByText(/The decision was made on rules version 1/)).closest('header')).toBeTruthy()
  expect(screen.getByText(/No, decided by Asha/).closest('p').textContent).toContain('rules version 1')
})

test('the history shows the answer that was given to a question', async () => {
  const history = [{ actor: 'Asha', action: 'asked why', why: null, at: '2026-12-30T10:00:00Z', question: 'Who decided?', answer: 'Asha did.' }]
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, history }] })
  render(<Candidate id={9} />)

  await tab('History')
  expect((await screen.findByRole('list', { name: 'History' })).textContent).toContain('Asha did.')
})

test('the short result counts must-haves only, and extras apart', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, group: 'not_met', good_met: 0, good_total: 1 }] })
  render(<Candidate id={9} />)

  expect((await screen.findByText('1 not met')).className).toContain('not-met')
  expect(screen.getByText('of 2 must-haves')).toBeTruthy()
  expect(screen.getByRole('heading', { name: 'Must have 1 of 2 met' })).toBeTruthy()
  expect(screen.getByRole('heading', { name: 'Good to have 0 of 1 met' })).toBeTruthy()
})

test('the result line hides nothing: not met and unclear are both said', async () => {
  const unclear = (rule) => ({ source: 'cv', kind: 'must', rule, outcome: 'unclear', reason: 'Not said.', quote: null, flag: null })
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, group: 'not_met',
    results: [done.results[1], unclear('Drives'), unclear('Speaks Tamil'), unclear('Has a licence')] }] })
  render(<Candidate id={9} />)

  expect((await screen.findByText('1 not met')).className).toContain('not-met')
  expect(screen.getByText('3 unclear').className).toContain('unclear')
  expect(screen.getByText('of 4 must-haves')).toBeTruthy()
})

const open = { to_ask: [{ kind: 'must', rule: 'Works until 2 am.', question: 'Can you?' }], group: 'not_met', seen: '4-9', chat: null }

test('someone who failed a must-have is decided next, and inviting stays a choice', async () => {
  const calls = fakeServer({
    'GET /api/candidates/9': [200, { ...done, ...open, next: 'ready for your decision', next_is_yours: true }],
    'POST /api/candidates/9/invite': [201, { path: '/chat/abc' }],
  })
  render(<Candidate id={9} />)

  expect((await screen.findByRole('button', { name: 'Decide yes or no' })).className).not.toContain('quiet')
  const invite = screen.getByRole('button', { name: 'Invite to chat' })
  expect(invite.className).toContain('quiet')
  expect(screen.getByRole('list', { name: 'Where this person is' }).querySelector('[aria-current]').textContent).toBe('Decision')
  fireEvent.click(invite)
  await waitFor(() => expect(calls.some((c) => c.key === 'POST /api/candidates/9/invite')).toBe(true))
})

test('after a decision nothing suggests inviting them first', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, ...open, decisions: [decision], history: [], next: 'draft the rejection', next_is_yours: true }] })
  render(<Candidate id={9} />)

  await screen.findByText(/No, decided by Asha/)
  expect(screen.getByRole('heading', { name: 'Never asked' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Yes' }))
  await tab('Chat')
  expect(screen.queryByText(/Not asked yet|decide anyway|more to ask/)).toBeNull()
  expect(screen.queryByRole('button', { name: /Invite/ })).toBeNull()
})

test('the sample scan can be opened, so that its text can be typed', async () => {
  const scan = { ...done, status: 'needs text', error: 'It may be a scan.', results: [] }
  fakeServer({ 'GET /api/candidates/9': [200, { ...scan, is_sample: true }] })
  render(<Candidate id={9} />)

  expect((await screen.findByRole('link', { name: 'Open the scan' })).getAttribute('href')).toBe('/api/sample/scan')
})

test('deciding while a must-have was never asked is pointed out', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, seen: '4-9', decisions: [], history: [],
    to_ask: [{ kind: 'must', rule: 'Works until 2 am.', question: 'Can you?' }, { kind: 'good', rule: 'Drives', question: 'Do you?' }] }] })
  render(<Candidate id={9} />)

  fireEvent.click(await screen.findByRole('button', { name: 'Yes' }))
  const warned = await screen.findByText(/Not asked yet/)
  expect(warned.textContent).toContain('Works until 2 am. You can invite') // one full stop, not two
  expect(warned.textContent).not.toContain('Drives')
})

const sent = { id: 3, kind: 'offer', text: 'Dear Meera', approved_by: 'Asha', sent_by: 'Asha', out_of_date: false }

test('a sent letter is not replaced by one stray click', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, decisions: [{ ...decision, choice: 'yes' }], history: [], letter: sent }] })
  render(<Candidate id={9} />)

  await tab('Letter')
  await screen.findByText(/Marked as sent by Asha/)
  expect(screen.getByText('Write a new one').closest('details').open).toBe(false)
  expect(screen.getByRole('button', { name: 'Draft the offer', hidden: true }).closest('details')).toBeTruthy()
})

test('an offer sent before the decision became no is pointed out, with the rejection ready to draft', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, decisions: [decision], history: [], letter: sent }] })
  render(<Candidate id={9} />)

  await tab('Letter')
  expect(await screen.findByText(/An earlier offer was already marked as sent/)).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Draft the rejection' }).closest('details')).toBeNull()
})

test('changing an approved letter says to approve it again', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, decisions: [{ ...decision, choice: 'yes' }], history: [],
    letter: { ...sent, sent_by: null } }] })
  render(<Candidate id={9} />)

  await tab('Letter')
  fireEvent.change(await screen.findByRole('textbox', { name: 'Letter' }), { target: { value: 'Dear Meera, more' } })

  expect(screen.getByText(/Approve it again/)).toBeTruthy()
})

test('once the manager settled a rule, the margin of the CV says so and no longer says what the CV alone said', async () => {
  const settled = { source: 'manager', kind: 'must', rule: 'Met a target', outcome: 'not met', reason: 'Checked by phone.', quote: null, flag: null, conflict: false,
    cv: { outcome: 'met', reason: 'Above target.', quote: 'Closed 118% of target', flag: null },
    chat: { outcome: 'not met', reason: 'Denied it.', quote: 'I never met one', flag: null } }
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, results: [settled, ...done.results.slice(1)] }] })
  render(<Candidate id={9} />)

  const note = await screen.findByRole('button', { name: 'Rule 1: Not met, settled by the manager. Open it.' })
  expect(note.textContent).toBe('1 Not met, settled')
  expect(screen.queryByRole('button', { name: /Rule 1: Met/ })).toBeNull()
  expect(screen.getByText('Closed 118% of target').className).toContain('not-met')
})

test('what the candidate asked is at the top of the page, with how to reach them', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, asked: ['Salary kitni hai?', 'Is Sunday off?'], applied_contact: '98000 11111' }] })
  render(<Candidate id={9} />)

  const note = (await screen.findByText(/asked in the chat/)).closest('.note')
  expect(within(note).getByText('Salary kitni hai?')).toBeTruthy()
  expect(within(note).getByText('Is Sunday off?')).toBeTruthy()
  expect(note.textContent).toContain('Scout did not answer')
  expect(note.textContent).toContain('98000 11111')
})

test('without a question from the candidate there is no such note', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, asked: [] }] })
  render(<Candidate id={9} />)

  await screen.findByRole('heading', { name: 'Meera Nair' })
  expect(screen.queryByText(/asked in the chat/)).toBeNull()
})

const chatted = {
  ...done, group: 'met', score: { now: 80, cv: 40, could_reach: 100 }, decisions: [],
  suggestion: { choice: 'check', why: 'The CV and the chat do not say the same about: Met a target.' },
  chat: { status: 'assessed', messages: [
    { from: 'scout', text: 'Where do you work?', reason: null }, { from: 'candidate', text: 'At Jeevan, three years.', reason: null }] },
  results: [
    { ...done.results[0], conflict: false, differs: true, cv: { ...done.results[0] },
      chat: { outcome: 'met', reason: 'Names a different employer from the CV.', quote: 'At Jeevan, three years.', flag: null } },
    { source: 'chat', kind: 'must', rule: 'Can work in Indore', outcome: 'met', reason: 'Says so.', quote: null, flag: null, cv: null },
    done.results[2]],
}

test('after a chat the page opens on the chat, with the score and what to look at before deciding', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, chatted] })
  render(<Candidate id={9} />)

  const score = await screen.findByRole('region', { name: 'Match score' })
  expect(screen.getByRole('tab', { name: 'Chat', selected: true })).toBeTruthy()
  expect(score.textContent).toContain('80 of 100')
  expect(score.textContent).toContain('Scout suggests: Check firstThe CV and the chat do not say the same about: Met a target.')
  expect(screen.getByRole('region', { name: 'Decision' }).textContent).toContain('Scout suggests: check first. You decide.')
  expect(score.textContent).toContain('40 from the CV alone, 80 after the chat. Could reach 100')
  expect(score.textContent).toContain('The chat gives different details from the CV. Rule 1')
  expect(score.textContent).toContain('Only their word in the chat, not in the CV. Rule 2')
  const first = await rule('Met a target') // told differently in the chat, so it is open, with both lines
  expect(first.getAttribute('aria-expanded')).toBe('true')
  expect(first.closest('li').textContent).toContain('Closed 118% of target')
  expect(first.closest('li').textContent).toContain('Names a different employer from the CV.')

  fireEvent.click(within(score).getByRole('button', { name: 'Rule 2' }))
  expect((await rule('Can work in Indore')).getAttribute('aria-expanded')).toBe('true')
  fireEvent.click(within(score).getByRole('button', { name: 'How it is counted' }))
  expect(score.textContent).toContain('Each must-have that is met counts 2 points')
})

test('clicking a rule while reading the chat stays in the chat', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, chatted] })
  render(<Candidate id={9} />)

  await openRule('Coached others')
  await openRule('Met a target')
  expect(screen.getByRole('tab', { name: 'Chat', selected: true })).toBeTruthy()
  expect(screen.getByText('At Jeevan, three years.', { selector: 'mark' }).className).toContain('active')
})

test('without a score, such as for a CV not read, nothing is shown', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, score: null }] })
  render(<Candidate id={9} />)

  await screen.findByRole('heading', { name: 'Meera Nair' })
  expect(screen.queryByRole('region', { name: 'Match score' })).toBeNull()
})

test('before the chat Scout suggests nothing', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, score: { now: 40, cv: 40, could_reach: 60 }, suggestion: null }] })
  render(<Candidate id={9} />)

  await screen.findByRole('region', { name: 'Match score' })
  expect(screen.queryByText(/Scout suggests/)).toBeNull()
})

test('the history keeps the score and the suggestion of the time of the decision', async () => {
  const history = [{ actor: 'Asha', action: 'decided', choice: 'yes', version: 1, why: 'Good.', at: '2026-12-30T10:00:00Z', score: 80, suggested: 'check' }]
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, history }] })
  render(<Candidate id={9} />)

  await tab('History')
  expect(screen.getByText('Match score then: 80 of 100. Scout suggested: check first.')).toBeTruthy()
})

test('what is hidden on the CV is hidden in a proof line too', async () => {
  const quote = 'I live at [ADDRESS_1] and closed 118%'
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, cv_text: `Meera Nair\n${quote}`, results: [{ ...done.results[1], kind: 'must', quote, flag: null, cv: null, chat: null, source: 'cv' }] }] })
  render(<Candidate id={9} />)

  expect((await screen.findByText('address hidden')).closest('mark')).toBeTruthy()
  expect(document.body.textContent).not.toContain('[ADDRESS_1]')
})

test('details told differently can be settled before the decision', async () => {
  const calls = fakeServer({ 'GET /api/candidates/9': [200, { ...chatted, seen: '4-9', results: chatted.results.map((r, i) => ({ ...r, rule_id: 20 + i })) }],
    'POST /api/candidates/9/resolve': [201, {}] })
  render(<Candidate id={9} />)

  fireEvent.click(await screen.findByLabelText('It is met'))
  fireEvent.change(screen.getByLabelText('Why'), { target: { value: 'They changed jobs in May.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Settle it' }))
  await waitFor(() => expect(calls.find((c) => c.key === 'POST /api/candidates/9/resolve').body).toEqual(
    { rule_id: 20, outcome: 'met', reason: 'They changed jobs in May.', seen: '4-9' }))
})

test('deciding against the suggestion is possible, but never by accident', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, decisions: [], suggestion: { choice: 'no', why: 'Must-have not met: Used a CRM.' } }] })
  render(<Candidate id={9} />)

  fireEvent.click(await screen.findByRole('button', { name: 'Yes' }))
  const bar = screen.getByRole('region', { name: 'Decision' })
  expect(bar.textContent).toContain('Scout suggests: do not go ahead. Must-have not met: Used a CRM. You can still decide yes')
  fireEvent.click(screen.getByRole('button', { name: 'No' }))
  expect(bar.textContent).not.toContain('You can still decide')
})

test('a yes that no longer fits the results is pointed out at the top', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, decisions: [{ ...decision, choice: 'yes' }] }] })
  render(<Candidate id={9} />)

  expect((await screen.findByText(/The decision is yes, and a must-have is not met/)).closest('header')).toBeTruthy()
})

test('a no to someone who gave a religious reason shows the advice first', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, decisions: [], suggestion: { choice: 'check', why: 'Must-have not met: Sundays. Get advice before you say no.' } }] })
  render(<Candidate id={9} />)

  fireEvent.click(await screen.findByRole('button', { name: 'No' }))
  expect(screen.getByRole('region', { name: 'Decision' }).textContent).toContain('Get advice before you say no. You can still decide no')
})

test('what is typed in the letter is still there after a click on a rule', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, decisions: [decision], letter: { id: 3, kind: 'rejection', text: 'Dear Meera', approved_by: null, sent_by: null, out_of_date: false } }] })
  render(<Candidate id={9} />)

  await tab('Letter')
  fireEvent.change(screen.getByRole('textbox', { name: 'Letter' }), { target: { value: 'Dear Meera, half typed' } })
  await openRule('Met a target') // shows its line in the CV
  expect(screen.getByRole('tab', { name: 'CV', selected: true })).toBeTruthy()
  await tab('Letter')

  expect(screen.getByRole('textbox', { name: 'Letter' }).value).toBe('Dear Meera, half typed')
})

test('pasted CV text is still there after a look at the history', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, status: 'needs text', error: 'It may be a scan.', results: [], history: [] }] })
  render(<Candidate id={9} />)

  fireEvent.change(await screen.findByLabelText('Text of the CV'), { target: { value: 'Half pasted' } })
  await tab('History')
  await tab('CV')

  expect(screen.getByLabelText('Text of the CV').value).toBe('Half pasted')
})

test('on a phone, a half typed reason is still there after a look at the CV', async () => {
  vi.stubGlobal('matchMedia', () => ({ matches: true, addEventListener() {}, removeEventListener() {} }))
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, results: [conflict] }] })
  render(<Candidate id={9} />)

  fireEvent.change(await screen.findByLabelText('Why'), { target: { value: 'Checked by' } })
  fireEvent.click(screen.getByRole('button', { name: 'In the CV' }))
  expect(screen.getByRole('tab', { name: 'CV', selected: true })).toBeTruthy()
  await tab('Rules')

  expect(screen.getByLabelText('Why').value).toBe('Checked by')
})

test('while a decision is being saved it cannot be switched to the other one', async () => {
  let answer
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, decisions: [] }],
    'POST /api/candidates/9/decision': () => new Promise((resolve) => { answer = resolve }) })
  render(<Candidate id={9} />)

  fireEvent.click(await screen.findByRole('button', { name: 'Yes' }))
  fireEvent.change(screen.getByLabelText(/^Why yes\?/), { target: { value: 'Strong sales.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save yes' }))
  expect(screen.getByRole('button', { name: 'No' }).disabled).toBe(true)
  await waitFor(() => expect(answer).toBeTruthy())
  answer([503, { detail: 'Try again.' }])

  expect(await screen.findByText('Try again.')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'No' }).disabled).toBe(false)
})

test('when the results changed, the new ones are shown and the decision can be saved with the same reason', async () => {
  let candidate = { ...done, seen: 'old', decisions: [] }
  const calls = fakeServer({
    'GET /api/candidates/9': () => [200, candidate],
    'POST /api/candidates/9/decision': (body) => {
      if (body.seen === 'new') return [201, {}]
      candidate = { ...candidate, seen: 'new', results: [{ ...done.results[0], reason: 'Changed since.' }] }
      return [409, { detail: 'Look at them, then save again.' }]
    },
  })
  render(<Candidate id={9} />)

  fireEvent.click(await screen.findByRole('button', { name: 'Yes' }))
  fireEvent.change(screen.getByLabelText(/^Why yes\?/), { target: { value: 'Strong sales.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save yes' }))
  expect(await screen.findByText('Look at them, then save again.')).toBeTruthy()
  expect((await openRule('Met a target')).textContent).toContain('Changed since.')
  expect(screen.getByLabelText(/^Why yes\?/).value).toBe('Strong sales.')
  fireEvent.click(screen.getByRole('button', { name: 'Save yes' }))

  await waitFor(() => expect(calls.filter((c) => c.key.startsWith('POST')).at(-1).body).toEqual(
    { choice: 'yes', reason: 'Strong sales.', seen: 'new', keep: false }))
})

test('when the results changed, a settle reason stays with its own rule', async () => {
  let candidate = { ...done, seen: 'old', results: [conflict] }
  const calls = fakeServer({
    'GET /api/candidates/9': () => [200, candidate],
    'POST /api/candidates/9/resolve': () => {
      candidate = { ...candidate, seen: 'new', results: [{ ...done.results[1], rule_id: 10 }, conflict] } // now the second in the list
      return [409, { detail: 'Look at them, then settle it again.' }]
    },
  })
  render(<Candidate id={9} />)

  fireEvent.click(await screen.findByLabelText('It is met'))
  fireEvent.change(screen.getByLabelText('Why'), { target: { value: 'Checked by phone.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Settle it' }))
  expect(await screen.findByText('Look at them, then settle it again.')).toBeTruthy()
  expect((await rule('Met a target')).getAttribute('aria-expanded')).toBe('true')
  fireEvent.click(screen.getByRole('button', { name: 'Settle it' }))

  await waitFor(() => expect(calls.filter((c) => c.key.startsWith('POST')).at(-1).body).toEqual(
    { rule_id: 11, outcome: 'met', reason: 'Checked by phone.', seen: 'new' }))
})

test('a marker in a reason never shows raw', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, results: [{ ...done.results[1], reason: '[NAME_1] says none.', flag: 'Look at [EMAIL_1].' }] }] })
  render(<Candidate id={9} />)

  expect((await openRule('Used a CRM')).textContent).toContain('name hidden says none.')
  expect(document.body.textContent).not.toMatch(/\[(NAME|EMAIL)_1\]/)
})
