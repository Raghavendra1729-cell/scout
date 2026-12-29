import { useEffect, useState } from 'react'
import * as api from '../api.js'

export default function Home({ go }) {
  const [home, setHome] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.getHome().then(setHome).catch((problem) => setError(problem.message))
  }, [])

  if (error) return <p role="alert">{error}</p>
  if (!home) return <p>Loading…</p>

  return (
    <>
      {home.waiting.length > 0 && (
        <section>
          <h2>Waiting for you</h2>
          <ul>
            {home.waiting.map((item) => (
              <li key={item.job_id}>
                <a href={`/jobs/${item.job_id}`}>{item.what}: {item.title}</a>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section>
        <h2>Jobs</h2>
        {home.jobs.length === 0 && <p>No jobs yet.</p>}
        <ul>
          {home.jobs.map((job) => (
            <li key={job.id}>
              <a href={`/jobs/${job.id}`}>{job.title}</a>{' '}
              <span className="hint">{job.version ? `Rules version ${job.version}` : 'No approved rules'}</span>
            </li>
          ))}
        </ul>
        <button className={home.waiting.length ? 'quiet' : ''} onClick={() => go('/jobs/new')}>Add a job</button>
      </section>
    </>
  )
}
