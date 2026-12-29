import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, test } from 'vitest'
import { fakeServer } from '../test/server.js'
import NewJob from './NewJob.jsx'

test('an uploaded job description fills the box for the manager to check', async () => {
  const calls = fakeServer({ 'POST /api/job-file': [200, { text: 'Ward nurse wanted' }] })
  render(<NewJob go={() => {}} />)

  const file = new File(['x'], 'jd.pdf', { type: 'application/pdf' })
  fireEvent.change(screen.getByLabelText('Or upload it (PDF or Word)'), { target: { files: [file] } })

  await waitFor(() => expect(screen.getByLabelText('Job description').value).toBe('Ward nurse wanted'))
  expect(calls[0].body.get('file').name).toBe('jd.pdf')
})
