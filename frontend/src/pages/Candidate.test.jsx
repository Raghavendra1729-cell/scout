import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { fakeServer } from '../test/server.js'
import Candidate from './Candidate.jsx'

const done = {
  id: 9, job_id: 7, job_title: 'Sales', name: 'Meera Nair', file_name: 'meera.pdf', status: 'done', error: null,
  version: 1, latest_version: 1, warnings: [], hidden_text: '[NAME_1]\nClosed 118% of target', model: 'm',
  results: [
    { kind: 'must', rule: 'Met a target', outcome: 'met', reason: 'Above target.', quote: 'Closed 118% of target', flag: null },
    { kind: 'must', rule: 'Used a CRM', outcome: 'not met', reason: 'Says none.', quote: 'No CRM used', flag: null },
    { kind: 'good', rule: 'Coached others', outcome: 'unclear', reason: 'Nothing said.', quote: null,
      flag: 'The AI answered "met" but its proof is not in the CV, so this is unclear.' },
  ],
}

test('each rule shows its outcome, reason and line from the CV side by side', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, done] })
  render(<Candidate id={9} />)

  expect(await screen.findByRole('heading', { name: 'Meera Nair' })).toBeTruthy()
  const rows = screen.getAllByRole('row').slice(1).map((row) => row.textContent)
  expect(rows[0]).toContain('Met a target')
  expect(rows[0]).toContain('Above target.')
  expect(rows[0]).toContain('Closed 118% of target')
  expect(rows[1]).toContain('Not met')
  expect(rows[2]).toContain('Unclear')
  expect(rows[2]).toContain('its proof is not in the CV')
  expect(screen.getByText('What the AI saw')).toBeTruthy()
})

test('an unreadable CV says so and shows no result', async () => {
  fakeServer({ 'GET /api/candidates/9': [200, { ...done, name: null, status: 'needs text', error: 'It may be a scan.', results: [], hidden_text: null }] })
  render(<Candidate id={9} />)

  expect(await screen.findByText(/This CV could not be read/)).toBeTruthy()
  expect(screen.getByText(/It may be a scan/)).toBeTruthy()
  expect(screen.queryByRole('table')).toBeNull()
})

test('a failed check can be retried and is not held against the person', async () => {
  let candidate = { ...done, status: 'failed', error: 'The AI service did not answer.', results: [] }
  const calls = fakeServer({
    'GET /api/candidates/9': () => [200, candidate],
    'POST /api/candidates/9/check': () => {
      candidate = done
      return [200, {}]
    },
  })
  render(<Candidate id={9} />)

  expect(await screen.findByText(/not a judgement on the candidate/)).toBeTruthy()
  expect(screen.queryByRole('table')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByRole('table')).toBeTruthy()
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

  expect(await screen.findByText('To be asked in the interview')).toBeTruthy()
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

  fireEvent.change(await screen.findByLabelText('Paste the text of the CV'), { target: { value: 'Meera Nair, sales' } })
  fireEvent.click(screen.getByRole('button', { name: 'Check this text' }))

  expect(await screen.findByText(/waiting to be checked/)).toBeTruthy()
  expect(calls.find((c) => c.key === 'PUT /api/candidates/9/text').body).toEqual({ text: 'Meera Nair, sales' })

  candidate = done
  expect(await screen.findByRole('table', {}, { timeout: 4000 })).toBeTruthy()
})
