import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, test } from 'vitest'
import { fakeServer } from '../test/server.js'
import Job from './Job.jsx'

const fresh = { id: 7, title: 'Ward nurse', description: 'Adult ward', draft: [], versions: [], unapproved_changes: false }
const rule = { key: 'k1', kind: 'must', text: 'Nursing registration', question: null }
const blank = { ...fresh, intake: { questions: [], answers: [] } }
const version1 = { number: 1, approved_by: 'Asha', approved_at: '2026-12-29T18:00:00Z', rules: [rule] }
const approved = { ...fresh, draft: [rule], versions: [version1] }
const nobody = { 'GET /api/jobs/7/candidates': [200, { candidates: [] }] }

test('rules are typed, marked must or good, and approved', async () => {
  let job = blank
  const calls = fakeServer({
    ...nobody,
    'GET /api/jobs/7': () => [200, job],
    'POST /api/jobs/7/approve': () => {
      job = approved
      return [201, { version: 1 }]
    },
  })
  render(<Job id={7} />)

  fireEvent.change(await screen.findByLabelText('Rule 1'), { target: { value: 'Nursing registration' } })
  fireEvent.click(screen.getByRole('button', { name: 'Add a rule' }))
  fireEvent.change(screen.getByLabelText('Rule 2'), { target: { value: 'ICU experience' } })
  fireEvent.change(screen.getByLabelText('Type of rule 2'), { target: { value: 'good' } })
  fireEvent.click(screen.getByRole('button', { name: 'Approve rules' }))

  expect(await screen.findByText(/Version 1 approved by Asha/)).toBeTruthy()
  expect(calls.find((c) => c.key === 'POST /api/jobs/7/approve').body).toEqual({
    base_version: 0,
    rules: [{ kind: 'must', text: 'Nursing registration', question: '', ask: false }, { kind: 'good', text: 'ICU experience', question: '', ask: false }],
  })
})

test('a refusal from the server is shown and the typing is kept', async () => {
  fakeServer({
    ...nobody,
    'GET /api/jobs/7': [200, blank],
    'POST /api/jobs/7/approve': [422, { detail: 'Add at least one must-have rule before approving.' }],
  })
  render(<Job id={7} />)

  fireEvent.change(await screen.findByLabelText('Rule 1'), { target: { value: 'ICU' } })
  fireEvent.click(screen.getByRole('button', { name: 'Approve rules' }))

  expect(await screen.findByText('Add at least one must-have rule before approving.')).toBeTruthy()
  expect(screen.getByLabelText('Rule 1').value).toBe('ICU')
})

test('approved rules are read only until the manager chooses to change them', async () => {
  const calls = fakeServer({
    ...nobody,
    'GET /api/jobs/7': [200, approved],
    'PUT /api/jobs/7/rules': [200, {}],
  })
  render(<Job id={7} />)

  expect(await screen.findByText(/Version 1 approved by Asha/)).toBeTruthy()
  expect(screen.queryByLabelText('Rule 1')).toBeNull()

  fireEvent.click(screen.getByRole('button', { name: 'Change rules' }))
  fireEvent.change(screen.getByLabelText('Rule 1'), { target: { value: 'Current registration' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save draft' }))

  expect(await screen.findByText('Draft saved. It is not approved yet.')).toBeTruthy()
  expect(calls.find((c) => c.key === 'PUT /api/jobs/7/rules').body).toEqual({
    rules: [{ kind: 'must', text: 'Current registration', question: '', ask: false }],
  })
})

test('earlier versions stay visible', async () => {
  const version2 = { ...version1, number: 2, rules: [{ ...rule, text: 'Current registration' }] }
  fakeServer({ ...nobody, 'GET /api/jobs/7': [200, { ...approved, draft: version2.rules, versions: [version2, version1] }] })
  render(<Job id={7} />)

  expect(await screen.findByText(/Version 2 approved by Asha/)).toBeTruthy()
  expect(screen.getByText(/Version 1, approved by Asha/)).toBeTruthy()
  expect(screen.getByText('Nursing registration')).toBeTruthy()
})

test('a saved draft is still there after closing and reopening the editor', async () => {
  let job = approved
  fakeServer({
    ...nobody,
    'GET /api/jobs/7': () => [200, job],
    'PUT /api/jobs/7/rules': (body) => {
      job = { ...approved, draft: body.rules, unapproved_changes: true }
      return [200, {}]
    },
  })
  render(<Job id={7} />)

  fireEvent.click(await screen.findByRole('button', { name: 'Change rules' }))
  fireEvent.change(screen.getByLabelText('Rule 1'), { target: { value: 'Current registration' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save draft' }))
  await screen.findByText('Draft saved. It is not approved yet.')
  fireEvent.click(screen.getByRole('button', { name: 'Close' }))
  fireEvent.click(screen.getByRole('button', { name: 'Change rules' }))

  expect(screen.getByLabelText('Rule 1').value).toBe('Current registration')
})

const progress = (part) => ({ total: 0, checked: 0, pending: 0, needs_text: 0, failed: 0, ...part })
const person = (part) => ({ status: 'done', version: 1, met: 0, not_met: 0, unclear: 0, group: 'met', good_met: 0, good_total: 0, name: null, ...part })
const row = (name) => screen.getByRole('link', { name }).closest('li').textContent

test('many CVs are uploaded together and progress is shown until they are checked', async () => {
  let listing = { candidates: [], progress: progress() }
  const calls = fakeServer({
    'GET /api/jobs/7': [200, approved],
    'GET /api/jobs/7/candidates': () => [200, listing],
    'POST /api/jobs/7/cvs': () => {
      listing = { candidates: [person({ id: 9, file_name: 'a.pdf', status: 'waiting', group: null })], progress: progress({ total: 2, checked: 1, pending: 1 }) }
      return [201, { added: [{ id: 9 }], refused: [{ file_name: 'virus.exe', why: 'Upload a PDF, Word or text file.' }] }]
    },
  })
  render(<Job id={7} />)

  const files = [new File(['1'], 'a.pdf'), new File(['2'], 'virus.exe')]
  fireEvent.change(await screen.findByLabelText('CV files (PDF, Word or text, up to 30, 5 MB each)'), { target: { files } })
  fireEvent.submit(screen.getByRole('button', { name: 'Upload and check' }).closest('form'))

  expect(await screen.findByText('1 of 2 checked. 1 still to do.')).toBeTruthy()
  expect(screen.getByText(/virus.exe: Upload a PDF/)).toBeTruthy()
  expect(calls.find((c) => c.key === 'POST /api/jobs/7/cvs').body.getAll('files').map((f) => f.name)).toEqual(['a.pdf', 'virus.exe'])

  listing = { candidates: [person({ id: 9, file_name: 'a.pdf' })], progress: progress({ total: 2, checked: 2 }) }
  expect(await screen.findByText('2 of 2 checked.', {}, { timeout: 4000 })).toBeTruthy()
})

test('candidates are shown in three groups, with the good-to-haves counted', async () => {
  fakeServer({
    'GET /api/jobs/7': [200, approved],
    'GET /api/jobs/7/candidates': [200, { progress: progress({ total: 4 }), candidates: [
      person({ id: 1, file_name: 'a.pdf', name: 'All Met', good_met: 2, good_total: 3 }),
      person({ id: 2, file_name: 'b.pdf', name: 'Some Unclear', group: 'check', next: 'invite to chat', next_is_yours: true }),
      person({ id: 3, file_name: 'c.pdf', name: 'Missing One', group: 'not_met', next: 'waiting for them to chat', next_is_yours: false }),
      person({ id: 4, file_name: 'scan.pdf', status: 'needs text', group: null }),
    ] }],
  })
  render(<Job id={7} />)

  await screen.findByRole('link', { name: 'All Met' })
  expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
    'All CV must-haves met (1)', 'Needs checking (1)', 'A must-have not met (1)', 'Not checked (1)'])
  expect(row('All Met')).toContain('2 of 3 good-to-haves')
  expect(screen.getByRole('link', { name: 'Invite to chat' }).getAttribute('href')).toBe('/candidates/2')
  expect(row('Missing One')).toContain('Waiting for them to chat')
  expect(screen.queryByRole('link', { name: 'Waiting for them to chat' })).toBeNull()
  expect(screen.getByText('1 person is waiting for you below.')).toBeTruthy()
})

test('the three steps show what is done and which is next', async () => {
  const stepsNow = () => screen.getAllByRole('listitem').slice(0, 3).map((li) => li.textContent)
  fakeServer({ ...nobody, 'GET /api/jobs/7': [200, blank] })
  const first = render(<Job id={7} />)
  await screen.findByLabelText('Rule 1')
  expect(stepsNow()).toEqual(['RulesNext', 'AdvertLater', 'CandidatesLater'])
  first.unmount()

  fakeServer({ ...nobody, 'GET /api/jobs/7': [200, { ...approved, advert: null }] })
  render(<Job id={7} />)
  await screen.findByText(/Version 1 approved by Asha/)
  expect(stepsNow()).toEqual(['RulesDone', 'AdvertNext', 'CandidatesReady'])
})

test('the job lists its candidates with what was found', async () => {
  fakeServer({
    'GET /api/jobs/7': [200, approved],
    'GET /api/jobs/7/candidates': [200, { candidates: [
      { id: 9, name: 'Meera Nair', file_name: 'meera.pdf', status: 'done', version: 1, met: 3, not_met: 1, unclear: 1, group: 'not_met' },
      { id: 10, name: null, file_name: 'scan.pdf', status: 'needs text', version: 1, met: 0, not_met: 0, unclear: 0 },
    ] }],
  })
  render(<Job id={7} />)

  expect(await screen.findByRole('link', { name: 'Meera Nair' })).toBeTruthy()
  expect(screen.getByText('Must-haves: 3 met, 1 not met, 1 unclear')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'scan.pdf' })).toBeTruthy()
  expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
    'All CV must-haves met (0)', 'Needs checking (0)', 'A must-have not met (1)', 'Not checked (1)'])
  expect(screen.getByText('Could not be read. Not judged.')).toBeTruthy()
})

test('counts from older rules say which version they are for', async () => {
  const version2 = { ...version1, number: 2 }
  fakeServer({
    'GET /api/jobs/7': [200, { ...approved, versions: [version2, version1] }],
    'GET /api/jobs/7/candidates': [200, { candidates: [
      { id: 9, name: 'Meera Nair', file_name: 'm.pdf', status: 'done', version: 1, met: 3, not_met: 1, unclear: 1, group: 'not_met' },
      { id: 11, name: 'Asha Rao', file_name: 'a.pdf', status: 'done', version: 2, met: 2, not_met: 0, unclear: 0, group: 'met' },
    ] }],
  })
  render(<Job id={7} />)

  await screen.findByRole('link', { name: 'Meera Nair' })
  expect(row('Meera Nair')).toContain('3 met, 1 not met, 1 unclear (for rules version 1; the rules are now version 2)')
  expect(row('Asha Rao')).toContain('2 met, 0 not met, 0 unclear')
  expect(row('Asha Rao')).not.toContain('rules version')
})

test('Scout asks, the manager answers, and the draft is theirs to edit and approve', async () => {
  let job = { ...fresh, intake: null }
  const calls = fakeServer({
    'GET /api/jobs/7': () => [200, job],
    'POST /api/jobs/7/questions': [200, { questions: ['How many years are needed?', 'Are there night shifts?'] }],
    'POST /api/jobs/7/draft': () => {
      job = {
        ...fresh, unapproved_changes: true,
        intake: { questions: [], answers: [], refused: [{ text: 'young and energetic', why: 'It shuts out others by age.' }] },
        draft: [{ kind: 'must', text: 'Two years on a ward', question: 'Where have you worked?' }],
      }
      return [200, {}]
    },
  })
  render(<Job id={7} />)

  fireEvent.change(await screen.findByLabelText('How many years are needed?'), { target: { value: 'Two' } })
  fireEvent.click(screen.getByRole('button', { name: 'Draft the rules' }))

  expect((await screen.findByLabelText('Rule 1')).value).toBe('Two years on a ward')
  expect(screen.getByLabelText('Interview question for rule 1').value).toBe('Where have you worked?')
  expect(screen.getByRole('heading', { name: 'Check the rules Scout drafted' })).toBeTruthy()
  expect(screen.getByText('Interview question')).toBeTruthy() // the second box says what it is, even when filled
  expect(screen.getByText('young and energetic')).toBeTruthy()
  expect(screen.getByText(/It shuts out others by age/)).toBeTruthy()
  expect(calls.find((c) => c.key === 'POST /api/jobs/7/draft').body).toEqual({ answers: ['Two', ''] })
})

test('the manager can skip Scout and write the rules', async () => {
  fakeServer({
    'GET /api/jobs/7': [200, { ...fresh, intake: null }],
    'POST /api/jobs/7/questions': [503, { detail: 'The AI service did not answer.' }],
  })
  render(<Job id={7} />)

  expect(await screen.findByText('The AI service did not answer.')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Write the rules myself' }))

  expect(screen.getByLabelText('Rule 1')).toBeTruthy()
})

test('a refused rule is shown with the reason', async () => {
  fakeServer({
    'GET /api/jobs/7': [200, blank],
    'POST /api/jobs/7/approve': [422, {
      detail: 'Scout will not use some of this wording. Change it and try again.',
      refused: [{ text: 'Under 30', why: 'It limits who can apply by age.' }],
    }],
  })
  render(<Job id={7} />)

  fireEvent.change(await screen.findByLabelText('Rule 1'), { target: { value: 'Under 30' } })
  fireEvent.click(screen.getByRole('button', { name: 'Approve rules' }))

  expect(await screen.findByText(/It limits who can apply by age/)).toBeTruthy()
  expect(screen.getByLabelText('Rule 1').value).toBe('Under 30')
})

test('a rule can be marked to ask in the interview', async () => {
  const calls = fakeServer({ 'GET /api/jobs/7': [200, blank], 'PUT /api/jobs/7/rules': [200, {}] })
  render(<Job id={7} />)

  fireEvent.change(await screen.findByLabelText('Rule 1'), { target: { value: 'Can work nights' } })
  fireEvent.click(screen.getByLabelText('Ask rule 1 in the interview, do not check the CV'))
  fireEvent.click(screen.getByRole('button', { name: 'Save draft' }))

  await screen.findByText('Draft saved. It is not approved yet.')
  expect(calls.find((c) => c.key === 'PUT /api/jobs/7/rules').body.rules[0].ask).toBe(true)
})

test('the manager has Scout draft the advert, edits it, approves it and can close the job', async () => {
  let job = { ...approved, advert: null, closed: false }
  const calls = fakeServer({
    ...nobody,
    'GET /api/jobs/7': () => [200, job],
    'POST /api/jobs/7/advert': [200, { advert: 'Wanted.', outreach: 'Hello.' }],
    'POST /api/jobs/7/advert/approve': () => {
      job = { ...job, advert: { advert: 'Wanted now.', outreach: 'Hello.', approved_by: 'Asha', rules_version: 1, apply_path: '/apply/abc' } }
      return [201, {}]
    },
    'POST /api/jobs/7/close': () => {
      job = { ...job, closed: true }
      return [200, {}]
    },
  })
  render(<Job id={7} />)

  fireEvent.click(await screen.findByRole('button', { name: 'Draft the advert' }))
  fireEvent.change(await screen.findByLabelText('Job advert'), { target: { value: 'Wanted now.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Approve these words' }))

  expect((await screen.findAllByText(/\/apply\/abc/)).length).toBe(2) // on its own and in the outreach message
  expect(calls.find((c) => c.key === 'POST /api/jobs/7/advert/approve').body).toEqual({ advert: 'Wanted now.', outreach: 'Hello.' })
  fireEvent.click(screen.getByRole('button', { name: 'Close this job' }))
  expect(await screen.findByText(/This job is closed/)).toBeTruthy()
})
