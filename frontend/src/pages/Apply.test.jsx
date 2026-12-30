import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { fakeServer } from '../test/server.js'
import Apply from './Apply.jsx'

const page = { title: 'Sales executive', advert: 'We are hiring.', open: true }

test('the applicant sees the advert, is told about AI, and sends a CV', async () => {
  const calls = fakeServer({ 'GET /api/apply/abc': [200, page], 'POST /api/apply/abc': [201, {}] })
  render(<Apply token="abc" />)

  expect(await screen.findByText('We are hiring.')).toBeTruthy()
  // What happens to the name is said as it is: one AI step does read it, to hide it from the one that judges.
  expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual([
    'Code takes out your email, phone number and links.',
    'One AI step reads your CV only to find your name, address, age and gender, so they can be hidden too.',
    'Another AI step gets the CV without them, and compares it with what the job needs.'])
  expect(screen.getByText(/A person decides/)).toBeTruthy()
  fireEvent.change(screen.getByLabelText('Your name'), { target: { value: 'Meera' } })
  fireEvent.change(screen.getByLabelText('Email or phone'), { target: { value: 'm@example.com' } })
  fireEvent.change(screen.getByLabelText('Choose your CV'), { target: { files: [new File(['x'], 'cv.pdf')] } })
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

async function fill() {
  fireEvent.change(await screen.findByLabelText('Your name'), { target: { value: 'Meera' } })
  fireEvent.change(screen.getByLabelText('Email or phone'), { target: { value: 'm@example.com' } })
  fireEvent.change(screen.getByLabelText('Choose your CV'), { target: { files: [new File(['x'], 'cv.pdf')] } })
  fireEvent.submit(screen.getByRole('button', { name: 'Send application' }).closest('form'))
}

test('the applicant is told when their file could not be read', async () => {
  fakeServer({ 'GET /api/apply/abc': [200, page], 'POST /api/apply/abc': [201, { unreadable: true }] })
  render(<Apply token="abc" />)
  await fill()

  expect(await screen.findByText(/could not read the text in it/)).toBeTruthy()
})

test('an error about the last file goes when another file is chosen', async () => {
  fakeServer({ 'GET /api/apply/abc': [200, page], 'POST /api/apply/abc': [422, { detail: 'The file is empty.' }] })
  render(<Apply token="abc" />)
  await fill()
  await screen.findByText('The file is empty.')

  fireEvent.change(screen.getByLabelText('Choose your CV'), { target: { files: [new File(['y'], 'other.pdf')] } })

  expect(screen.queryByText('The file is empty.')).toBeNull()
})
