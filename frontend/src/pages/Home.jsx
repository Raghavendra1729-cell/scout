import { useEffect, useState } from 'react'
import * as api from '../api.js'
import { Action, Problem, cap } from '../ui.jsx'

// The waiting list as one list per job, in the order the server gave.
function byJob(items) {
  const jobs = new Map()
  for (const item of items) jobs.set(item.job_id, [...(jobs.get(item.job_id) ?? []), item])
  return [...jobs.values()]
}

export default function Home({ go }) {
  const [home, setHome] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.getHome().then(setHome).catch((problem) => setError(problem.message))
  }, [])

  if (!home) return error ? <Problem>{error} Reload the page to try again.</Problem> : <p>Loading…</p>

  const open = async (action) => go(`/jobs/${(await action()).id}`)

  return (
    <>
      <h1>Home</h1>

      <div className="panel">
        <h2>Try the sample job</h2>
        <p>A made-up cafe job with rules, an advert and five made-up CVs, so you can see every step.</p>
        <div className="buttons">
          <Action className={home.jobs.length ? 'quiet' : undefined} working="Opening…" run={() => open(api.openSample)}>
            Try the sample job
          </Action>
          {home.sample_id && (
            <Action className="quiet" working="Making a fresh one…" run={() => open(api.resetSample)}>Reset the sample</Action>
          )}
        </div>
      </div>

      <section>
        <h2>Waiting for you ({home.waiting.length})</h2>
        {home.waiting.length === 0 && <p className="hint">Nothing needs you right now.</p>}
        {byJob(home.waiting).map((items) => (
          <div key={items[0].job_id}>
            <h3>{items[0].title} ({items.length})</h3>
            <ul className="rows">
              {items.map((item) => (
                <li key={`${item.candidate_id}-${item.what}`}>
                  {item.who && <a href={`/candidates/${item.candidate_id}`}>{item.who}</a>}
                  <a className="todo" href={item.candidate_id ? `/candidates/${item.candidate_id}` : `/jobs/${item.job_id}`}>
                    {cap(item.what)}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </section>

      <section>
        <h2>Your jobs</h2>
        {home.jobs.length === 0 && <p>No jobs yet.</p>}
        <ul className="rows">
          {home.jobs.map((job) => (
            <li key={job.id}>
              <a href={`/jobs/${job.id}`}>{job.title}</a>
              <span className="hint">{job.version ? `Rules version ${job.version}` : 'No approved rules'}</span>
            </li>
          ))}
        </ul>
        <div className="buttons">
          <button type="button" className={home.jobs.length ? undefined : 'quiet'} onClick={() => go('/jobs/new')}>Add a job</button>
        </div>
      </section>
    </>
  )
}
