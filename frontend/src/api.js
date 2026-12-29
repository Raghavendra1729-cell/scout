// All calls to the backend live in this file.

export async function getHealth() {
  // A 503 still carries the answer (which part is down), so the status is not checked here.
  const response = await fetch('/api/health')
  return response.json()
}
