import { useEffect, useState } from 'react'
import * as api from './api.js'
import Apply from './pages/Apply.jsx'
import DemoNotice from './DemoNotice.jsx'
import Candidate from './pages/Candidate.jsx'
import Chat from './pages/Chat.jsx'
import Home from './pages/Home.jsx'
import Job from './pages/Job.jsx'
import Login from './pages/Login.jsx'
import NewJob from './pages/NewJob.jsx'

export default function App() {
  // A candidate's or applicant's link: no name, no manager pages.
  const [, kind, token] = window.location.pathname.match(/^\/(chat|apply)\/([\w-]+)$/) ?? []
  if (token) {
    return (
      <>
        <DemoNotice />
        <main className="narrow">{kind === 'chat' ? <Chat token={token} /> : <Apply token={token} />}</main>
      </>
    )
  }
  return <ManagerApp />
}

function ManagerApp() {
  const [name, setName] = useState(undefined) // undefined: not known yet, null: logged out
  const [path, setPath] = useState(window.location.pathname)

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

  function go(to) {
    window.history.pushState({}, '', to)
    setPath(to)
  }

  function link(event) {
    const anchor = event.target.closest('a[href^="/"]')
    if (!anchor || event.metaKey || event.ctrlKey) return
    event.preventDefault()
    go(anchor.getAttribute('href'))
  }

  if (name === undefined) return <p>Loading…</p>
  if (name === null) return <Login onLogin={setName} />

  const jobId = path.match(/^\/jobs\/(\d+)$/)?.[1]
  const candidateId = path.match(/^\/candidates\/(\d+)$/)?.[1]

  return (
    <div onClick={link}>
      <DemoNotice />
      <header>
        <a href="/" className="brand">Scout</a>
        <span>
          {name} (name not verified)
          <button className="plain" onClick={() => api.logout().finally(() => setName(null))}>Change name</button>
        </span>
      </header>
      <main>
        {candidateId ? <Candidate key={candidateId} id={Number(candidateId)} />
          : jobId ? <Job key={jobId} id={Number(jobId)} go={go} />
          : path === '/jobs/new' ? <NewJob go={go} />
          : <Home go={go} />}
      </main>
    </div>
  )
}
