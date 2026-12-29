import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import Home from './Home.jsx'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

// Only the network is faked.
function serverAnswers(status, body) {
  vi.stubGlobal('fetch', async () => new Response(JSON.stringify(body), { status }))
}

test('shows that app and database are up', async () => {
  serverAnswers(200, { app: 'ok', database: 'ok' })
  render(<Home />)
  expect(await screen.findByText('App: ok. Database: ok.')).toBeTruthy()
})

test('shows that the database is down', async () => {
  serverAnswers(503, { app: 'ok', database: 'down' })
  render(<Home />)
  expect(await screen.findByText('App: ok. Database: down.')).toBeTruthy()
})

test('says so when the server cannot be reached', async () => {
  vi.stubGlobal('fetch', async () => {
    throw new TypeError('network')
  })
  render(<Home />)
  expect(await screen.findByText('Cannot reach the server.')).toBeTruthy()
})
