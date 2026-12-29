import { useEffect, useState } from 'react'
import { getHealth } from '../api.js'

export default function Home() {
  const [status, setStatus] = useState('Checking…')

  useEffect(() => {
    getHealth()
      .then((health) => setStatus(`App: ${health.app}. Database: ${health.database}.`))
      .catch(() => setStatus('Cannot reach the server.'))
  }, [])

  return (
    <main>
      <h1>Scout</h1>
      <p>An AI recruiter that recommends and records. A person decides.</p>
      <p>{status}</p>
    </main>
  )
}
