// All calls to the backend live in this file.

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

async function call(method, path, body) {
  let response
  try {
    response = await fetch(path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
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
    const message = typeof answer.detail === 'string' ? answer.detail : 'Please check what you typed.'
    throw new ApiError(response.status, message)
  }
  return answer
}

export const me = () => call('GET', '/api/me')
export const login = (passcode, name) => call('POST', '/api/login', { passcode, name })
export const logout = () => call('POST', '/api/logout')
export const getHome = () => call('GET', '/api/home')
export const addJob = (title, description) => call('POST', '/api/jobs', { title, description })
export const getJob = (id) => call('GET', `/api/jobs/${id}`)
export const saveRules = (id, rules) => call('PUT', `/api/jobs/${id}/rules`, { rules })
export const approveRules = (id, rules, baseVersion) =>
  call('POST', `/api/jobs/${id}/approve`, { rules, base_version: baseVersion })
