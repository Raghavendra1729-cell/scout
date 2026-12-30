import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, test } from 'vitest'
import { useEffect, useState } from 'react'
import * as api from '../api.js'
import { fakeServer } from '../test/server.js'
import HomePage from './Home.jsx'

// App.jsx loads this for the page, because the sidebar shows it too.
function Home({ go }) {
  const [home, setHome] = useState(null)
  useEffect(() => { api.getHome().then(setHome) }, [])
  return <HomePage home={home} go={go} />
}

test('one row per job says how many people are at each step, and leads to the first of them', async () => {
  fakeServer({
    'GET /api/home': [200, {
      waiting: [
        { job_id: 7, candidate_id: null, title: 'Ward nurse', who: null, what: 'Write and approve the rules' },
        { job_id: 3, candidate_id: 9, title: 'Cook', who: 'Asha', what: 'invite to chat' },
        { job_id: 3, candidate_id: 10, title: 'Cook', who: 'Ravi', what: 'ready for your decision' },
        { job_id: 3, candidate_id: 11, title: 'Cook', who: 'Mira', what: 'invite to chat' },
        { job_id: 3, candidate_id: 12, title: 'Cook', who: 'scan.pdf', what: 'could not be read, paste its text' },
        { job_id: 3, candidate_id: 13, title: 'Cook', who: 'Omar', what: 'send the offer and mark it as sent' },
      ],
      jobs: [{ id: 7, title: 'Ward nurse', version: null, cvs: 0, done: 0 }, { id: 4, title: 'Porter', version: 1, cvs: 2, done: 2 },
        { id: 3, title: 'Cook', version: 2, cvs: 8, done: 3, is_sample: true }],
    }],
  })
  render(<Home go={() => {}} />)

  expect(await screen.findByRole('heading', { name: '5 people are waiting for you' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Write and approve the rules' }).getAttribute('href')).toBe('/jobs/7')
  expect(screen.getByRole('link', { name: 'Cook' }).getAttribute('href')).toBe('/jobs/3')
  const row = (title) => screen.getByRole('rowheader', { name: new RegExp(title) }).textContent
  expect(row('Cook')).toBe('CookSample8 CVs, 3 done')
  expect(row('Porter')).toBe('Porter2 CVs, all done')
  // Jobs that need someone come first.
  expect(screen.getAllByRole('rowheader').map((th) => th.querySelector('a').textContent)).toEqual(['Ward nurse', 'Cook', 'Porter'])
  const count = (name) => screen.getByRole('link', { name })
  expect(count('2 to invite for Cook, start with Asha').getAttribute('href')).toBe('/candidates/9')
  expect(count('1 to decide for Cook, start with Ravi').getAttribute('href')).toBe('/candidates/10')
  expect(count('1 to send for Cook, start with Omar').getAttribute('href')).toBe('/candidates/13')
  expect(count('1 to sort out for Cook, start with scan.pdf').getAttribute('href')).toBe('/candidates/12')
})

test('with no jobs, three steps say what to do, starting with adding one', async () => {
  fakeServer({ 'GET /api/home': [200, { waiting: [], jobs: [] }] })
  render(<Home go={() => {}} />)

  expect(await screen.findByRole('heading', { name: 'From a pile of CVs to an offer' })).toBeTruthy()
  expect(screen.getAllByRole('listitem').map((li) => li.firstChild.textContent)).toEqual(['Add a job', 'Add the CVs', 'Chat, decide, send'])
  expect(screen.getByRole('button', { name: 'Add a job' })).toBeTruthy()
})

test('the sample job is one click away and can be reset', async () => {
  const calls = fakeServer({
    'GET /api/home': [200, { waiting: [{ job_id: 7, candidate_id: 9, title: 'Sample', who: 'Asha', what: 'ready for your decision' }], jobs: [{ id: 7, title: 'Sample', version: 1 }], sample_id: null }],
    'POST /api/sample': [201, { id: 7 }],
  })
  const went = []
  render(<Home go={(to) => went.push(to)} />)

  expect((await screen.findByRole('link', { name: '1 to decide for Sample, start with Asha' })).getAttribute('href')).toBe('/candidates/9')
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
