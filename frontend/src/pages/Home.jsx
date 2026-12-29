import { useEffect, useState } from 'react'
import * as api from '../api.js'

// The waiting list as one list per job, in the order the server gave.
const byJob = (items) => Object.values(Object.groupBy(items, (item) => `job ${item.job_id}`))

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
          <h2>Waiting for you ({home.waiting.length})</h2>
          {byJob(home.waiting).map((items) => (
            <div key={items[0].job_id}>
              <h3>{items[0].title} ({items.length})</h3>
              <ul>
                {items.map((item) => (
                  <li key={`${item.candidate_id}-${item.what}`}>
                    <a href={item.candidate_id ? `/candidates/${item.candidate_id}` : `/jobs/${item.job_id}`}>
                      {item.who ? `${item.who}: ${item.what}` : item.what}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          ))}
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
