import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import App from './App.jsx'
import { fakeServer } from './test/server.js'

const emptyHome = [200, { waiting: [], jobs: [] }]

const banner = /This is a public demo: anyone with the site can see what is uploaded here/

test('a visitor types only a name and is in', async () => {
  const calls = fakeServer({
    'GET /api/me': [401, { detail: 'Please log in' }],
    'POST /api/login': [200, { name: 'Asha' }],
    'GET /api/home': emptyHome,
  })
  render(<App />)

  fireEvent.change(await screen.findByLabelText('Your name'), { target: { value: 'Asha' } })
  expect(screen.queryByLabelText('Passcode')).toBeNull()
  expect(screen.getByText(banner)).toBeTruthy()
  expect(screen.getByText(/It is not verified/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Start' }))

  expect(await screen.findByRole('button', { name: 'Add a job' })).toBeTruthy()
  expect(screen.getByText(/Public demo. Anyone can see what is uploaded here/)).toBeTruthy()
  expect(screen.getByText(/Asha \(not verified\)/)).toBeTruthy()
  expect(calls.find((c) => c.key === 'POST /api/login').body).toEqual({ name: 'Asha' })
})

test('pasting a job takes the manager to Scout\'s questions', async () => {
  const calls = fakeServer({
    'GET /api/me': [200, { name: 'Asha' }],
    'GET /api/home': emptyHome,
    'POST /api/jobs': [201, { id: 7 }],
    'GET /api/jobs/7': [200, { id: 7, title: 'Ward nurse', description: 'Ward', draft: [], versions: [], unapproved_changes: false, intake: null }],
    'POST /api/jobs/7/questions': [200, { questions: ['How many years?'] }],
  })
  render(<App />)

  fireEvent.click(await screen.findByRole('button', { name: 'Add a job' }))
  fireEvent.change(screen.getByLabelText('Job title'), { target: { value: 'Ward nurse' } })
  fireEvent.change(screen.getByLabelText('Job description'), { target: { value: 'Ward' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save and continue' }))

  expect(await screen.findByLabelText('How many years?')).toBeTruthy()
  expect(window.location.pathname).toBe('/jobs/7')
  expect(calls.find((c) => c.key === 'POST /api/jobs').body).toEqual({ title: 'Ward nurse', description: 'Ward' })
})

test('a candidate with a private link is not asked for a name', async () => {
  window.history.pushState({}, '', '/chat/abc')
  const calls = fakeServer({ 'GET /api/chat/abc': [200, { job_title: 'Sales', status: 'invited', messages: [] }] })
  render(<App />)

  expect(await screen.findByRole('heading', { name: 'Interview for Sales' })).toBeTruthy()
  expect(calls.map((c) => c.key)).toEqual(['GET /api/chat/abc'])
  window.history.pushState({}, '', '/')
})
