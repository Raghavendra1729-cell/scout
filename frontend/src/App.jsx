import { useCallback, useEffect, useState } from 'react'
import * as api from './api.js'
import DemoNotice from './DemoNotice.jsx'
import Apply from './pages/Apply.jsx'
import Candidate from './pages/Candidate.jsx'
import Chat from './pages/Chat.jsx'
import Home from './pages/Home.jsx'
import Job from './pages/Job.jsx'
import Login from './pages/Login.jsx'
import NewJob from './pages/NewJob.jsx'
import Sidebar from './shell/Sidebar.jsx'

export default function App() {
  // A candidate's or applicant's link: no name, no manager pages.
  const [, kind, token] = window.location.pathname.match(/^\/(chat|apply)\/([\w-]+)$/) ?? []
  if (token) {
    return (
      <div className="old">
        <DemoNotice />
        <main className="narrow">{kind === 'chat' ? <Chat token={token} /> : <Apply token={token} />}</main>
      </div>
    )
  }
  return <ManagerApp />
}

function ManagerApp() {
  const [name, setName] = useState(undefined) // undefined: not known yet, null: logged out
  const [path, setPath] = useState(window.location.pathname)
  const [home, setHome] = useState(null) // the jobs and who is waiting: the sidebar and the home page both show it
  const [openJob, setOpenJob] = useState(null) // the job of the candidate on screen
  const [problem, setProblem] = useState('')

  useEffect(() => {
    api.me().then((answer) => setName(answer.name)).catch(() => setName(null))

    const moved = () => setPath(window.location.pathname)
    const loggedOut = () => setName(null)
    window.addEventListener('popstate', moved)
    window.addEventListener('logged-out', loggedOut)
    return () => {
      window.removeEventListener('popstate', moved)
      window.removeEventListener('logged-out', loggedOut)
    }
  }, [])

  const refresh = useCallback(
    () => api.getHome().then((found) => { setHome(found); setProblem('') }).catch((error) => setProblem(error.message)), [])
  useEffect(() => {
    if (name) refresh()
  }, [name, path, refresh])

  function go(to) {
    window.history.pushState({}, '', to)
    setPath(to)
    window.scrollTo?.(0, 0)
  }

  function link(event) {
    const anchor = event.target.closest('a[href^="/"]')
    if (!anchor || anchor.target || event.metaKey || event.ctrlKey) return
    event.preventDefault()
    go(anchor.getAttribute('href'))
  }

  if (name === undefined) return <p className="loading">Loading…</p>
  if (name === null) return <div className="old"><Login onLogin={setName} /></div>

  const jobId = Number(path.match(/^\/jobs\/(\d+)$/)?.[1]) || null
  const candidateId = Number(path.match(/^\/candidates\/(\d+)$/)?.[1]) || null
  const older = jobId || path === '/jobs/new' // not redesigned yet

  return (
    <div className="shell" onClick={link}>
      <Sidebar home={home} path={path} jobId={candidateId ? openJob : jobId} name={name} onLogout={() => api.logout().finally(() => setName(null))} />
      <div className={older ? 'stage old' : 'stage'}>
        {candidateId ? <Candidate key={candidateId} id={candidateId} onJob={setOpenJob} onChange={refresh} />
          : jobId ? <main><Job key={jobId} id={jobId} go={go} /></main>
          : path === '/jobs/new' ? <main><NewJob go={go} /></main>
          : <Home home={home} problem={problem} go={go} />}
      </div>
    </div>
  )
}
