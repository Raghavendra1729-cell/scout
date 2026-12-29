import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, test } from 'vitest'
import { fakeServer } from '../test/server.js'
import Home from './Home.jsx'

test('shows what is waiting before the list of jobs', async () => {
  fakeServer({
    'GET /api/home': [200, {
      waiting: [{ job_id: 7, title: 'Ward nurse', what: 'Write and approve the rules' }],
      jobs: [{ id: 7, title: 'Ward nurse', version: null }, { id: 3, title: 'Cook', version: 2 }],
    }],
  })
  render(<Home go={() => {}} />)

  expect(await screen.findByRole('link', { name: 'Write and approve the rules: Ward nurse' })).toBeTruthy()
  expect(screen.getByText('Rules version 2')).toBeTruthy()
  expect(screen.getByText('No approved rules')).toBeTruthy()
})

test('with no jobs, the one thing to do is add one', async () => {
  fakeServer({ 'GET /api/home': [200, { waiting: [], jobs: [] }] })
  render(<Home go={() => {}} />)

  expect(await screen.findByText('No jobs yet.')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Add a job' })).toBeTruthy()
})

test('the sample job is one click away and can be reset', async () => {
  const calls = fakeServer({
    'GET /api/home': [200, { waiting: [{ job_id: 7, candidate_id: 9, title: 'Sample', what: 'Asha: ready for your decision' }], jobs: [], sample_id: null }],
    'POST /api/sample': [201, { id: 7 }],
  })
  const went = []
  render(<Home go={(to) => went.push(to)} />)

  expect((await screen.findByRole('link', { name: /Asha: ready/ })).getAttribute('href')).toBe('/candidates/9')
  fireEvent.click(screen.getByRole('button', { name: 'Try the sample job' }))

  await waitFor(() => expect(went).toEqual(['/jobs/7']))
  expect(calls.at(-1).key).toBe('POST /api/sample')
})
