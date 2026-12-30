import * as api from '../api.js'
import { Action, Problem } from '../ui.jsx'
import { COLUMNS, rows } from './home.js'

const people = (count) => (count === 1 ? '1 person is' : `${count} people are`)

/** The number, leading to the first of those people. From there Next goes through the rest. */
function Count({ items, title, job }) {
  if (!items.length) return <span className="unseen">0</span>
  return (
    <a className="count" href={`/candidates/${items[0].candidate_id}`}
      aria-label={`${items.length} ${title.toLowerCase()} for ${job}, start with ${items[0].who}`}>{items.length}</a>
  )
}

/** Done means they were told yes or no. */
function Cvs({ total, done }) {
  if (!total) return <span className="cvs hint">No CVs yet</span>
  return (
    <span className="cvs hint">
      {total} {total === 1 ? 'CV' : 'CVs'}, {done === total ? 'all' : done} done
      <span className="cvs-line" aria-hidden="true"><span style={{ width: `${(100 * done) / total}%` }} /></span>
    </span>
  )
}

function Jobs({ home }) {
  return (
    <table className="jobs">
      <thead>
        <tr><th scope="col">Job</th>{COLUMNS.map((column) => <th scope="col" key={column.key}>{column.title}</th>)}</tr>
      </thead>
      <tbody>
        {rows(home).map((job) => (
          <tr key={job.id}>
            <th scope="row">
              <a href={`/jobs/${job.id}`}>{job.title}</a>
              {job.is_sample && <span className="hint tag">Sample</span>}
              {job.version && <Cvs total={job.cvs} done={job.done} />}
              {job.todo && job.version && <span className="hint">{job.todo}</span>}
            </th>
            {job.version ? COLUMNS.map((column) => (
              <td key={column.key} data-title={column.title} className={job[column.key].length ? undefined : 'none'}><Count items={job[column.key]} title={column.title} job={job.title} /></td>
            )) : (
              <td className="job-todo" colSpan={COLUMNS.length}><a href={`/jobs/${job.id}`}>{job.todo}</a> before adding CVs</td>
            )}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function FirstTime() {
  return (
    <ol className="first-steps">
      <li><h2>Add a job</h2><p>Paste the job description. Scout drafts the rules, and you approve them.</p></li>
      <li><h2>Add the CVs</h2><p>Scout checks each one against your rules and marks the lines that prove it.</p></li>
      <li><h2>Chat, decide, send</h2><p>Scout asks what the CV leaves open. You say yes or no, and it drafts the letter.</p></li>
    </ol>
  )
}

export default function Home({ home, problem, go }) {
  if (!home) return <main className="home">{problem ? <Problem>{problem} Reload the page to try again.</Problem> : <p>Loading…</p>}</main>

  const open = async (action) => go(`/jobs/${(await action()).id}`)
  const count = home.waiting.filter((item) => item.who).length
  const empty = home.jobs.length === 0

  return (
    <main className="home">
      <div className="home-top">
        <h1>{empty ? 'From a pile of CVs to an offer' : count ? `${people(count)} waiting for you` : 'Nobody is waiting for you'}</h1>
        <div className="home-start">
          <button type="button" onClick={() => go('/jobs/new')}>Add a job</button>
          <Action className="quiet" working="Opening…" run={() => open(api.openSample)}>Try the sample job</Action>
          {home.sample_id && <Action className="plain" working="Making a fresh one…" run={() => open(api.resetSample)}>Start the sample again</Action>}
        </div>
      </div>
      {empty ? <FirstTime /> : <Jobs home={home} />}
    </main>
  )
}
