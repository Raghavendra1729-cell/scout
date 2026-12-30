// Stands in for the backend in page tests. Only the network is faked.
import { vi } from 'vitest'

// routes: { 'GET /api/home': [200, body] }, or a function returning that pair.
export function fakeServer(routes) {
  const calls = []
  vi.stubGlobal('fetch', async (path, options = {}) => {
    const key = `${options.method || 'GET'} ${path}`
    const body = typeof options.body === 'string' ? JSON.parse(options.body) : options.body
    calls.push({ key, body })
    const route = routes[key]
    if (!route) throw new Error(`no fake for ${key}`)
    const [status, answer] = await (typeof route === 'function' ? route(body) : route)
    return new Response(JSON.stringify(answer), { status })
  })
  return calls
}
