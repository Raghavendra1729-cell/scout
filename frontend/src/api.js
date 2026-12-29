// All calls to the backend live in this file.

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

// What to say when the server sent no words of its own.
function unexplained(status) {
  if (status === 413) return 'That is too large to send. Each CV can be up to 5 MB.'
  if (status >= 500) return 'Something went wrong on our side. Wait a moment and try again.'
  return 'Something in the form was not accepted. Check what you typed and try again.'
}

async function call(method, path, body) {
  let response
  try {
    response = await fetch(path, {
      method,
      // For a file upload the browser sets the content type itself.
      headers: body && !(body instanceof FormData) ? { 'Content-Type': 'application/json' } : undefined,
      body: body instanceof FormData ? body : body && JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.')
  }
  const answer = await response.json().catch(() => ({}))
  if (!response.ok) {
    // An expired session sends the manager back to the login page.
    if (response.status === 401 && path !== '/api/login' && path !== '/api/me') {
      window.dispatchEvent(new Event('logged-out'))
    }
    const message = typeof answer.detail === 'string' ? answer.detail : unexplained(response.status)
    const error = new ApiError(response.status, message)
    error.refused = answer.refused
    throw error
  }
  return answer
}

export const me = () => call('GET', '/api/me')
export const login = (name) => call('POST', '/api/login', { name })
export const logout = () => call('POST', '/api/logout')
export const getHome = () => call('GET', '/api/home')
export const addJob = (title, description) => call('POST', '/api/jobs', { title, description })
export const getJob = (id) => call('GET', `/api/jobs/${id}`)
export const saveRules = (id, rules) => call('PUT', `/api/jobs/${id}/rules`, { rules })
export const approveRules = (id, rules, baseVersion) =>
  call('POST', `/api/jobs/${id}/approve`, { rules, base_version: baseVersion })
export const draftAdvert = (id) => call('POST', `/api/jobs/${id}/advert`)
export const approveAdvert = (id, words) => call('POST', `/api/jobs/${id}/advert/approve`, words)
export const closeJob = (id, closed) => call('POST', `/api/jobs/${id}/close`, { closed })
export const getApplyPage = (token) => call('GET', `/api/apply/${token}`)
export function sendApplication(token, name, contact, file) {
  const form = new FormData()
  form.append('name', name)
  form.append('contact', contact)
  form.append('file', file)
  return call('POST', `/api/apply/${token}`, form)
}
export const openSample = () => call('POST', '/api/sample')
export const resetSample = () => call('POST', '/api/sample/reset')
export const getCandidates = (jobId) => call('GET', `/api/jobs/${jobId}/candidates`)
export const getCandidate = (id) => call('GET', `/api/candidates/${id}`)
export const decide = (id, choice, reason, seen, keep) =>
  call('POST', `/api/candidates/${id}/decision`, { choice, reason, seen, keep })
export const invite = (id) => call('POST', `/api/candidates/${id}/invite`)
export const assessChat = (id) => call('POST', `/api/candidates/${id}/assess`)
export const resolve = (id, ruleId, outcome, reason, seen) =>
  call('POST', `/api/candidates/${id}/resolve`, { rule_id: ruleId, outcome, reason, seen })
export const getChat = (token) => call('GET', `/api/chat/${token}`)
export const startChat = (token) => call('POST', `/api/chat/${token}/start`)
export const sendAnswer = (token, text, replyTo) => call('POST', `/api/chat/${token}/answer`, { text, reply_to: replyTo })
export const askForPerson = (token) => call('POST', `/api/chat/${token}/person`)
export const draftLetter = (id, terms) => call('POST', `/api/candidates/${id}/letter`, terms)
export const editLetter = (id, text) => call('PUT', `/api/letters/${id}`, { text })
export const approveLetter = (id, text) => call('POST', `/api/letters/${id}/approve`, { text })
export const letterSent = (id) => call('POST', `/api/letters/${id}/sent`)
export const askWhy = (id, question) => call('POST', `/api/candidates/${id}/ask`, { question })
export const retryCheck = (id) => call('POST', `/api/candidates/${id}/check`)
export const pasteText = (id, text) => call('PUT', `/api/candidates/${id}/text`, { text })
export function uploadCvs(jobId, files) {
  const form = new FormData()
  files.forEach((file) => form.append('files', file))
  return call('POST', `/api/jobs/${jobId}/cvs`, form)
}
export const askQuestions = (id) => call('POST', `/api/jobs/${id}/questions`)
export const draftRules = (id, answers) => call('POST', `/api/jobs/${id}/draft`, { answers })
export function readJobFile(file) {
  const form = new FormData()
  form.append('file', file)
  return call('POST', '/api/job-file', form)
}
