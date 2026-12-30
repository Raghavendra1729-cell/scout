import { useEffect, useState } from 'react'
import * as api from '../api.js'
import Tabs from '../shell/Tabs.jsx'
import { Problem } from '../ui.jsx'
import Advert from './job/Advert.jsx'
import Candidates from './job/Candidates.jsx'
import Rules from './job/Rules.jsx'

/** One job: its candidates, its rules and its advert. All three stay loaded, so nothing typed is lost by looking at another. */
export default function Job({ id, onChange = () => {} }) {
  const [job, setJob] = useState(null)
  const [listing, setListing] = useState(null)
  const [tab, setTab] = useState('candidates')
  const [problem, setProblem] = useState('')

  const load = async () => setJob(await api.getJob(id))
  const list = async () => { setListing(await api.getCandidates(id)); setProblem(''); onChange() }
  const say = (error) => setProblem(`${error.message} Reload the page to try again.`)

  useEffect(() => {
    api.getJob(id).then((found) => {
      setJob(found)
      if (!found.versions.length) setTab('rules') // nothing can be checked before the rules are approved
    }).catch(say)
    api.getCandidates(id).then(setListing).catch(say)
  }, [id])

  // While CVs are being checked, look again every couple of seconds.
  const pending = !!job && listing?.progress?.pending > 0
  useEffect(() => {
    if (!pending) return
    const timer = setInterval(() => list().catch(say), 2000)
    return () => clearInterval(timer)
  }, [pending])

  if (!job) return <main className="job">{problem ? <Problem>{problem}</Problem> : <p>Loading…</p>}</main>

  const latest = job.versions[0]
  const people = listing?.candidates ?? []
  const waiting = people.filter((person) => person.next_is_yours).length

  // New rules mean new checks, so the manager sees the candidates again.
  async function approved() {
    await load()
    await list()
    setTab('candidates')
  }

  const first = !latest && <p className="empty">Approve the rules first. <button type="button" className="plain" onClick={() => setTab('rules')}>Go to the rules</button></p>
  const panel = (key, content) => (
    <div role="tabpanel" id={tab === key ? 'sheet' : undefined} aria-labelledby={`tab-${key}`} hidden={tab !== key} key={key}>{content}</div>
  )

  return (
    <main className="job">
      <header>
        <h1>{job.title}</h1>
        <p className="job-line">
          {job.is_sample && <span>A sample with made-up people.</span>}
          {job.closed && <strong>Closed, it takes no applications.</strong>}
          <span>{!latest ? 'Next: agree the rules.'
            : !listing ? 'Loading the candidates…'
            : !people.length ? 'Next: add CVs, or write the advert to get an apply link.'
              : pending ? 'Scout is checking the CVs.'
                : waiting ? `${waiting} ${waiting === 1 ? 'person is' : 'people are'} waiting for you.` : 'Nothing needs you right now.'}</span>
        </p>
      </header>
      {problem && <Problem>{problem}</Problem>}
      <Tabs open={tab} onOpen={setTab} tabs={[
        ['candidates', people.length ? `Candidates (${people.length})` : 'Candidates'],
        ['rules', latest ? `Rules, version ${latest.number}` : 'Rules'],
        ['advert', job.advert ? 'Advert' : 'Advert, not written'],
      ]} />
      {panel('candidates', first || (
        <>
          {job.unapproved_changes && (
            <p className="note">The rules have changes that are not approved yet, so they are not used. <button type="button" className="plain" onClick={() => setTab('rules')}>See the changes</button></p>
          )}
          <Candidates id={id} listing={listing} latest={latest?.number} reload={list} onAdvert={() => setTab('advert')} />
        </>
      ))}
      {panel('rules', <Rules id={id} job={job} reload={load} onApproved={approved} />)}
      {panel('advert', first || <Advert id={id} job={job} latest={latest?.number} reload={load} />)}
    </main>
  )
}
