import { useEffect, useState } from 'react'

/** How many people in this job wait for the manager. Lines without a person, such as "write the rules", are not people. */
export const peopleWaiting = (home, jobId) => home.waiting.filter((item) => item.job_id === jobId && item.who).length

/** Always on the left. On a phone it is a top bar, and the rest opens with Menu. */
export default function Sidebar({ home, path, jobId, name, onLogout }) {
  const [open, setOpen] = useState(false)
  useEffect(() => setOpen(false), [path])

  const here = (active) => (active ? 'page' : undefined)

  return (
    <div className={open ? 'side open' : 'side'}>
      <div className="side-top">
        <a className="wordmark" href="/">Scout</a>
        <button type="button" className="menu-button" aria-expanded={open} aria-controls="menu" onClick={() => setOpen(!open)}>
          {open ? 'Close' : 'Menu'}
        </button>
      </div>
      <nav className="side-menu" id="menu" aria-label="Main">
        <ul>
          <li><a href="/" aria-current={here(path === '/')}>Home</a></li>
          <li><a href="/jobs/new" aria-current={here(path === '/jobs/new')}>Add a job</a></li>
        </ul>
        <div className="side-jobs">
          <h2>Jobs</h2>
          {home?.jobs.length === 0 && <p className="side-empty">None yet.</p>}
          <ul>
            {home?.jobs.map((job) => {
              const count = peopleWaiting(home, job.id)
              return (
                <li key={job.id}>
                  <a href={`/jobs/${job.id}`} aria-current={here(jobId === job.id)}>
                    <span className="side-title" title={job.title}>{job.title}</span>
                    {count > 0 && <span className="waiting-count">{count}<span className="unseen"> waiting for you</span></span>}
                  </a>
                </li>
              )
            })}
          </ul>
        </div>
        <p className="side-who">
          {name} (not verified)
          <button type="button" className="plain" onClick={onLogout}>Change name</button>
        </p>
      </nav>
      <p className="side-demo">Public demo. Anyone can see what is uploaded here, so please use made-up CVs.</p>
    </div>
  )
}
