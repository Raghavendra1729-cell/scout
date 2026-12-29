import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, test } from 'vitest'
import { fakeServer } from '../test/server.js'
import Home from './Home.jsx'

test('shows what is waiting before the list of jobs, grouped by job with counts', async () => {
  fakeServer({
    'GET /api/home': [200, {
      waiting: [
        { job_id: 7, candidate_id: null, title: 'Ward nurse', who: null, what: 'Write and approve the rules' },
        { job_id: 3, candidate_id: 9, title: 'Cook', who: 'Asha', what: 'invite to chat' },
        { job_id: 3, candidate_id: 10, title: 'Cook', who: 'Ravi', what: 'ready for your decision' },
      ],
      jobs: [{ id: 7, title: 'Ward nurse', version: null }, { id: 3, title: 'Cook', version: 2 }],
    }],
  })
  render(<Home go={() => {}} />)

  expect((await screen.findByRole('link', { name: 'Write and approve the rules' })).getAttribute('href')).toBe('/jobs/7')
  expect(screen.getByRole('link', { name: 'Asha' }).getAttribute('href')).toBe('/candidates/9')
  expect(screen.getByRole('link', { name: 'Invite to chat' }).getAttribute('href')).toBe('/candidates/9')
  expect(screen.getByRole('heading', { name: 'Waiting for you (3)' })).toBeTruthy()
  expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Ward nurse (1)', 'Cook (2)'])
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
    'GET /api/home': [200, { waiting: [{ job_id: 7, candidate_id: 9, title: 'Sample', who: 'Asha', what: 'ready for your decision' }], jobs: [], sample_id: null }],
    'POST /api/sample': [201, { id: 7 }],
  })
  const went = []
  render(<Home go={(to) => went.push(to)} />)

  expect((await screen.findByRole('link', { name: 'Ready for your decision' })).getAttribute('href')).toBe('/candidates/9')
  fireEvent.click(screen.getByRole('button', { name: 'Try the sample job' }))

  await waitFor(() => expect(went).toEqual(['/jobs/7']))
  expect(calls.at(-1).key).toBe('POST /api/sample')
})

test('a button shows it is working, and says what went wrong next to it', async () => {
  let answer
  fakeServer({
    'GET /api/home': [200, { waiting: [], jobs: [] }],
    'POST /api/sample': () => answer,
  })
  answer = [503, { detail: 'The AI service did not answer. Try again.' }]
  render(<Home go={() => {}} />)

  fireEvent.click(await screen.findByRole('button', { name: 'Try the sample job' }))

  expect(screen.getByRole('button', { name: 'Opening…' }).disabled).toBe(true)
  expect((await screen.findByRole('alert')).textContent).toBe('The AI service did not answer. Try again.')
  expect(screen.getByRole('button', { name: 'Try the sample job' }).disabled).toBe(false)
})
