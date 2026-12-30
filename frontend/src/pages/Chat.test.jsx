import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { fakeServer } from '../test/server.js'
import Chat from './Chat.jsx'

const invited = { job_title: 'Sales executive', status: 'invited', messages: [] }
const asked = { ...invited, status: 'started', messages: [{ id: 1, from: 'scout', text: 'Which CRM have you used?' }] }

test('before anything is asked the candidate is told what happens', async () => {
  const calls = fakeServer({ 'GET /api/chat/abc': [200, invited], 'POST /api/chat/abc/start': [200, asked] })
  render(<Chat token="abc" />)

  expect(await screen.findByText(/You are talking to an AI, not a person/)).toBeTruthy()
  expect(screen.getByText(/saved word for word/)).toBeTruthy()
  expect(screen.getByText(/A person decides/)).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Ask for a person instead' })).toBeTruthy()
  expect(calls.map((c) => c.key)).toEqual(['GET /api/chat/abc'])

  fireEvent.click(screen.getByRole('button', { name: 'Start' }))
  expect(await screen.findByText('Which CRM have you used?')).toBeTruthy()
})

test('an answer is sent for the question on screen, and the next one appears', async () => {
  const next = { ...asked, messages: [...asked.messages, { id: 2, from: 'candidate', text: 'Salesforce.' }, { id: 3, from: 'scout', text: 'Can you work nights?' }] }
  const calls = fakeServer({ 'GET /api/chat/abc': [200, asked], 'POST /api/chat/abc/answer': [200, next] })
  render(<Chat token="abc" />)

  fireEvent.change(await screen.findByLabelText('Your answer'), { target: { value: 'Salesforce.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))

  expect(await screen.findByText('Can you work nights?')).toBeTruthy()
  expect(screen.getByLabelText('Your answer').value).toBe('')
  expect(calls.at(-1).body).toEqual({ text: 'Salesforce.', reply_to: 1 })
})

test('asking for a person is confirmed once, then closes the chat', async () => {
  const calls = fakeServer({ 'GET /api/chat/abc': [200, asked], 'POST /api/chat/abc/person': [200, { ...asked, status: 'wants person' }] })
  render(<Chat token="abc" />)

  fireEvent.click(await screen.findByRole('button', { name: 'Ask for a person instead' }))
  expect(calls.map((c) => c.key)).toEqual(['GET /api/chat/abc']) // one stray tap closes nothing
  fireEvent.click(screen.getByRole('button', { name: 'Yes, ask for a person' }))

  expect(await screen.findByText(/A person from the hiring team will get in touch/)).toBeTruthy()
  expect(screen.queryByLabelText('Your answer')).toBeNull()
})

test('a finished chat says what happens next', async () => {
  fakeServer({ 'GET /api/chat/abc': [200, { ...asked, status: 'finished' }] })
  render(<Chat token="abc" />)

  expect(await screen.findByText(/That was the last question/)).toBeTruthy()
})

test('a half typed answer is still there after a reload', async () => {
  fakeServer({ 'GET /api/chat/xyz': [200, asked] })
  const first = render(<Chat token="xyz" />)
  fireEvent.change(await screen.findByLabelText('Your answer'), { target: { value: 'Salesfor' } })
  first.unmount()

  render(<Chat token="xyz" />)

  expect((await screen.findByLabelText('Your answer')).value).toBe('Salesfor')
})

test('a wrong link says so', async () => {
  fakeServer({ 'GET /api/chat/nope': [404, { detail: 'This link does not work.' }] })
  render(<Chat token="nope" />)

  expect(await screen.findByText('This link does not work.')).toBeTruthy()
})

test('an answer already sent is not left in the box under the next question after a reload', async () => {
  fakeServer({ 'GET /api/chat/one': [200, asked] })
  const first = render(<Chat token="one" />)
  fireEvent.change(await screen.findByLabelText('Your answer'), { target: { value: 'Salesforce.' } })
  first.unmount() // reloaded while it was sending, and the server saved it

  const next = { ...asked, messages: [...asked.messages, { id: 2, from: 'candidate', text: 'Salesforce.' }, { id: 3, from: 'scout', text: 'Can you work nights?' }] }
  fakeServer({ 'GET /api/chat/one': [200, next] })
  render(<Chat token="one" />)

  await screen.findByText('Can you work nights?')
  expect(screen.getByLabelText('Your answer').value).toBe('')
})

test('the candidate sees which question they are on, and when the answer is nearly full', async () => {
  fakeServer({ 'GET /api/chat/abc': [200, { ...asked, questions: 5, question_number: 2 }] })
  render(<Chat token="abc" />)

  expect(await screen.findByText('Question 2 of 5')).toBeTruthy()
  fireEvent.change(screen.getByLabelText('Your answer'), { target: { value: 'a'.repeat(1900) } })
  expect(screen.getByText('100 characters left.')).toBeTruthy()
})

test('while the answer is being read it is on screen already, with a typing sign', async () => {
  let done
  fakeServer({ 'GET /api/chat/abc': [200, asked], 'POST /api/chat/abc/answer': () => new Promise((resolve) => { done = resolve }) })
  render(<Chat token="abc" />)
  fireEvent.change(await screen.findByLabelText('Your answer'), { target: { value: 'Salesforce.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))

  expect((await screen.findByText('The AI is reading your answer')).closest('[role=status]')).toBeTruthy()
  expect(screen.getByText('Salesforce.')).toBeTruthy()
  done([503, { detail: 'The AI service did not answer. Try again.' }])

  // Nothing typed is lost when it fails.
  expect(await screen.findByText('The AI service did not answer. Try again.')).toBeTruthy()
  expect(screen.getByLabelText('Your answer').value).toBe('Salesforce.')
  expect(screen.queryByText('The AI is reading your answer')).toBeNull()
})

test('writing that you want a person opens the choice, with the question still there', async () => {
  fakeServer({ 'GET /api/chat/t0k': [200, { job_title: 'Guard', status: 'started', offer_person: true, questions: 2, question_number: 1,
    messages: [{ id: 1, from: 'scout', text: 'Which nights?' }, { id: 2, from: 'candidate', text: 'I want a human' }, { id: 3, from: 'scout', text: 'You can have a person instead of me.' }, { id: 4, from: 'scout', text: 'Which nights?' }] }] })
  render(<Chat token="t0k" />)

  expect(await screen.findByRole('button', { name: 'Yes, ask for a person' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Keep chatting' }))
  expect(screen.getByRole('button', { name: 'Ask for a person instead' })).toBeTruthy()
})

test('an answer that was saved before the connection dropped is not left for the next question', async () => {
  const next = { ...asked, messages: [...asked.messages, { id: 2, from: 'candidate', text: 'Salesforce.' }, { id: 3, from: 'scout', text: 'Can you work nights?' }] }
  let chat = asked
  fakeServer({
    'GET /api/chat/two': () => [200, chat],
    'POST /api/chat/two/answer': () => {
      chat = next
      return [409, { detail: 'The chat had moved on.' }]
    },
  })
  render(<Chat token="two" />)

  fireEvent.change(await screen.findByLabelText('Your answer'), { target: { value: 'Salesforce.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))

  expect(await screen.findByText('Can you work nights?')).toBeTruthy()
  expect(screen.getByText('The chat had moved on.')).toBeTruthy()
  expect(screen.getByLabelText('Your answer').value).toBe('')
})

test('an answer that was not saved stays in the box when the chat moved on', async () => {
  let chat = asked
  fakeServer({
    'GET /api/chat/six': () => [200, chat],
    'POST /api/chat/six/answer': () => {
      chat = { ...asked, messages: [...asked.messages, { id: 2, from: 'candidate', text: 'None.' }, { id: 3, from: 'scout', text: 'Can you work nights?' }] }
      return [409, { detail: 'The chat had moved on.' }]
    },
  })
  render(<Chat token="six" />)

  fireEvent.change(await screen.findByLabelText('Your answer'), { target: { value: 'Salesforce.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))

  expect(await screen.findByText('Can you work nights?')).toBeTruthy()
  expect(screen.getByLabelText('Your answer').value).toBe('Salesforce.')
})
