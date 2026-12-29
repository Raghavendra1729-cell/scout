import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { fakeServer } from '../test/server.js'
import Apply from './Apply.jsx'

const page = { title: 'Sales executive', advert: 'We are hiring.', open: true }

test('the applicant sees the advert, is told about AI, and sends a CV', async () => {
  const calls = fakeServer({ 'GET /api/apply/abc': [200, page], 'POST /api/apply/abc': [201, {}] })
  render(<Apply token="abc" />)

  expect(await screen.findByText('We are hiring.')).toBeTruthy()
  expect(screen.getByText(/AI reads your CV/)).toBeTruthy()
  expect(screen.getByText(/A person decides/)).toBeTruthy()
  fireEvent.change(screen.getByLabelText('Your name'), { target: { value: 'Meera' } })
  fireEvent.change(screen.getByLabelText('Email or phone'), { target: { value: 'm@example.com' } })
  fireEvent.change(screen.getByLabelText('Your CV (PDF, Word or text, up to 5 MB)'), { target: { files: [new File(['x'], 'cv.pdf')] } })
  fireEvent.submit(screen.getByRole('button', { name: 'Send application' }).closest('form'))

  expect(await screen.findByText(/We have received your application/)).toBeTruthy()
  const body = calls.at(-1).body
  expect([body.get('name'), body.get('contact'), body.get('file').name]).toEqual(['Meera', 'm@example.com', 'cv.pdf'])
})

test('a closed job takes no applications', async () => {
  fakeServer({ 'GET /api/apply/abc': [200, { ...page, open: false }] })
  render(<Apply token="abc" />)

  expect(await screen.findByText(/no longer taking applications/)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Send application' })).toBeNull()
})
