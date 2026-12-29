import { useEffect, useState } from 'react'
import * as api from '../api.js'

export default function Home({ go }) {
  const [home, setHome] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.getHome().then(setHome).catch((problem) => setError(problem.message))
  }, [])

  async function sample(action) {
    setError('')
    try {
      go(`/jobs/${(await action()).id}`)
    } catch (problem) {
      setError(problem.message)
    }
  }

  if (error && !home) return <p role="alert">{error}</p>
  if (!home) return <p>Loading…</p>

  return (
    <>
      {home.waiting.length > 0 && (
        <section>
          <h2>Waiting for you</h2>
          <ul>
            {home.waiting.map((item) => (
              <li key={`${item.job_id}-${item.candidate_id}-${item.what}`}>
                <a href={item.candidate_id ? `/candidates/${item.candidate_id}` : `/jobs/${item.job_id}`}>{item.what}: {item.title}</a>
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
      <section>
        <h2>Just looking?</h2>
        <p className="hint">A made-up job with rules, an advert and five made-up CVs.</p>
        <button className="quiet" onClick={() => sample(api.openSample)}>Try the sample job</button>{' '}
        {home.sample_id && <button className="quiet" onClick={() => sample(api.resetSample)}>Reset the sample</button>}
        {error && <p role="alert">{error}</p>}
      </section>
    </>
  )
}
