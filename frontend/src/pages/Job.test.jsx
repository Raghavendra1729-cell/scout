import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { fakeServer } from '../test/server.js'
import Job from './Job.jsx'

const fresh = { id: 7, title: 'Ward nurse', description: 'Adult ward', draft: [], versions: [], unapproved_changes: false }
const rule = { key: 'k1', kind: 'must', text: 'Nursing registration' }
const version1 = { number: 1, approved_by: 'Asha', approved_at: '2026-12-29T18:00:00Z', rules: [rule] }
const approved = { ...fresh, draft: [rule], versions: [version1] }

test('rules are typed, marked must or good, and approved', async () => {
  let job = fresh
  const calls = fakeServer({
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
    rules: [{ kind: 'must', text: 'Nursing registration' }, { kind: 'good', text: 'ICU experience' }],
  })
})

test('a refusal from the server is shown and the typing is kept', async () => {
  fakeServer({
    'GET /api/jobs/7': [200, fresh],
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
    rules: [{ kind: 'must', text: 'Current registration' }],
  })
})

test('earlier versions stay visible', async () => {
  const version2 = { ...version1, number: 2, rules: [{ ...rule, text: 'Current registration' }] }
  fakeServer({ 'GET /api/jobs/7': [200, { ...approved, draft: version2.rules, versions: [version2, version1] }] })
  render(<Job id={7} />)

  expect(await screen.findByText(/Version 2 approved by Asha/)).toBeTruthy()
  expect(screen.getByText(/Version 1, approved by Asha/)).toBeTruthy()
  expect(screen.getByText('Nursing registration')).toBeTruthy()
})

test('a saved draft is still there after closing and reopening the editor', async () => {
  let job = approved
  fakeServer({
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
