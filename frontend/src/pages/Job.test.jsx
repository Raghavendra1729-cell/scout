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

test('a CV is uploaded and its candidate opened', async () => {
  const calls = fakeServer({
    ...nobody,
    'GET /api/jobs/7': [200, approved],
    'POST /api/jobs/7/cvs': [201, { candidate_id: 9 }],
  })
  const went = []
  render(<Job id={7} go={(to) => went.push(to)} />)

  const file = new File(['pdf'], 'meera.pdf', { type: 'application/pdf' })
  fireEvent.change(await screen.findByLabelText('CV file (PDF, Word or text, up to 5 MB)'), { target: { files: [file] } })
  fireEvent.submit(screen.getByRole('button', { name: 'Check this CV' }).closest('form'))

  await waitFor(() => expect(went).toEqual(['/candidates/9']))
  expect(calls.find((c) => c.key === 'POST /api/jobs/7/cvs').body.get('file').name).toBe('meera.pdf')
})

test('the job lists its candidates with what was found', async () => {
  fakeServer({
    'GET /api/jobs/7': [200, approved],
    'GET /api/jobs/7/candidates': [200, { candidates: [
      { id: 9, name: 'Meera Nair', file_name: 'meera.pdf', status: 'done', version: 1, met: 3, not_met: 1, unclear: 1 },
      { id: 10, name: null, file_name: 'scan.pdf', status: 'needs text', version: 1, met: 0, not_met: 0, unclear: 0 },
    ] }],
  })
  render(<Job id={7} />)

  expect(await screen.findByRole('link', { name: 'Meera Nair' })).toBeTruthy()
  expect(screen.getByText('3 met, 1 not met, 1 unclear')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'scan.pdf' })).toBeTruthy()
  expect(screen.getByText('Could not be read. Not judged.')).toBeTruthy()
})

test('counts from older rules say which version they are for', async () => {
  const version2 = { ...version1, number: 2 }
  fakeServer({
    'GET /api/jobs/7': [200, { ...approved, versions: [version2, version1] }],
    'GET /api/jobs/7/candidates': [200, { candidates: [
      { id: 9, name: 'Meera Nair', file_name: 'm.pdf', status: 'done', version: 1, met: 3, not_met: 1, unclear: 1 },
      { id: 11, name: 'Asha Rao', file_name: 'a.pdf', status: 'done', version: 2, met: 2, not_met: 0, unclear: 0 },
    ] }],
  })
  render(<Job id={7} />)

  expect(await screen.findByText('3 met, 1 not met, 1 unclear (for rules version 1; the rules are now version 2)')).toBeTruthy()
  expect(screen.getByText('2 met, 0 not met, 0 unclear')).toBeTruthy()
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
