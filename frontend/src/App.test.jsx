import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import App from './App.jsx'
import { fakeServer } from './test/server.js'

const emptyHome = [200, { waiting: [], jobs: [] }]

test('a visitor logs in with a passcode and name, then sees the home page', async () => {
  const calls = fakeServer({
    'GET /api/me': [401, { detail: 'Please log in' }],
    'POST /api/login': [200, { name: 'Asha' }],
    'GET /api/home': emptyHome,
  })
  render(<App />)

  fireEvent.change(await screen.findByLabelText('Your name'), { target: { value: 'Asha' } })
  fireEvent.change(screen.getByLabelText('Passcode'), { target: { value: 'open' } })
  fireEvent.click(screen.getByRole('button', { name: 'Log in' }))

  expect(await screen.findByRole('button', { name: 'Add a job' })).toBeTruthy()
  expect(calls.find((c) => c.key === 'POST /api/login').body).toEqual({ passcode: 'open', name: 'Asha' })
})

test('a wrong passcode says so', async () => {
  fakeServer({
    'GET /api/me': [401, {}],
    'POST /api/login': [401, { detail: 'Wrong passcode' }],
  })
  render(<App />)

  fireEvent.change(await screen.findByLabelText('Your name'), { target: { value: 'Asha' } })
  fireEvent.change(screen.getByLabelText('Passcode'), { target: { value: 'guess' } })
  fireEvent.click(screen.getByRole('button', { name: 'Log in' }))

  expect(await screen.findByText('Wrong passcode')).toBeTruthy()
})

test('pasting a job takes the manager to its rules', async () => {
  const calls = fakeServer({
    'GET /api/me': [200, { name: 'Asha' }],
    'GET /api/home': emptyHome,
    'POST /api/jobs': [201, { id: 7 }],
    'GET /api/jobs/7': [200, { id: 7, title: 'Ward nurse', description: 'Ward', draft: [], versions: [], unapproved_changes: false }],
  })
  render(<App />)

  fireEvent.click(await screen.findByRole('button', { name: 'Add a job' }))
  fireEvent.change(screen.getByLabelText('Job title'), { target: { value: 'Ward nurse' } })
  fireEvent.change(screen.getByLabelText('Job description'), { target: { value: 'Ward' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save and write rules' }))

  expect(await screen.findByRole('button', { name: 'Approve rules' })).toBeTruthy()
  expect(window.location.pathname).toBe('/jobs/7')
  expect(calls.find((c) => c.key === 'POST /api/jobs').body).toEqual({ title: 'Ward nurse', description: 'Ward' })
})
