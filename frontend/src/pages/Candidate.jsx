import { useEffect, useMemo, useState } from 'react'
import * as api from '../api.js'
import { Problem } from '../ui.jsx'
import { useMedia } from '../useMedia.js'
import AskWhy from './candidate/AskWhy.jsx'
import Conversation from './candidate/Conversation.jsx'
import Cv from './candidate/Cv.jsx'
import DecisionBar from './candidate/DecisionBar.jsx'
import History from './candidate/History.jsx'
import Letter from './candidate/Letter.jsx'
import Rules from './candidate/Rules.jsx'
import Score from './candidate/Score.jsx'
import Tabs from '../shell/Tabs.jsx'
import Top from './candidate/Top.jsx'
import Unread from './candidate/Unread.jsx'
import { marksIn, said } from './candidate/marks.js'
import { canInvite } from './candidate/steps.js'

const TABS = [['cv', 'CV'], ['chat', 'Chat'], ['letter', 'Letter'], ['history', 'History']]

/** Must-haves first, so that the numbers in the list and in the CV's margin run in the order they are shown. */
const inOrder = (found) => ({ ...found, results: ['must', 'good'].flatMap((kind) => found.results.filter((r) => r.kind === kind)) })

/** The rule to open first: a conflict, then a must-have not met or unclear, then what the chat tells differently. */
function firstToRead(results) {
  const order = [(r) => r.conflict, (r) => r.outcome === 'not met', (r) => r.kind === 'must' && r.outcome === 'unclear', (r) => r.differs,
    (r) => r.outcome === 'unclear', () => true]
  for (const is of order) if (results.some(is)) return results.findIndex(is)
  return null
}

const showRule = () => setTimeout(() => document.querySelector('.rule-lines .open')?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' }))

/** One candidate: their marked CV on the left, the rules on the right, the decision always at the bottom. */
export default function Candidate({ id, onJob = () => {}, onChange = () => {} }) {
  const [candidate, setCandidate] = useState(null)
  const [people, setPeople] = useState([])
  const [problem, setProblem] = useState('')
  const phone = useMedia('(max-width: 60rem)')
  const [tab, setTab] = useState('rules') // on a wide screen the rules are always there, so this shows the CV
  const [active, setActive] = useState(null) // the open rule
  const [stroke, setStroke] = useState(null) // the last proof line to draw: { rule, count }
  const [asking, setAsking] = useState(false)
  const [focus, setFocus] = useState(0) // counts up to move the keyboard to Yes and No

  const load = () => api.getCandidate(id).then((found) => setCandidate(inOrder(found)))
  const loadOrSay = () => load().catch((error) => setProblem(`${error.message} Reload the page to try again.`))

  useEffect(() => {
    api.getCandidate(id).then(inOrder).then((found) => {
      setCandidate(found)
      setActive(firstToRead(found.results))
      if (found.chat?.status === 'assessed' && !found.decisions?.length) setTab(phone ? 'rules' : 'chat') // the chat is what is new
      onJob(found.job_id)
      api.getCandidates(found.job_id).then((list) => setPeople(list.candidates)).catch(() => {}) // only for Previous and Next
    }).catch((error) => setProblem(`${error.message} Reload the page to try again.`))
  }, [id])

  // While the check is waiting or running, look again every couple of seconds.
  const pending = candidate?.status === 'waiting' || candidate?.status === 'in progress'
  useEffect(() => {
    if (!pending) return
    const timer = setTimeout(loadOrSay, 2000)
    return () => clearTimeout(timer)
  }, [candidate])

  const marked = useMemo(
    () => new Set(marksIn(candidate?.cv_text ?? '', candidate?.results ?? [], 'cv').map((mark) => mark.rule)), [candidate])

  if (!candidate) return <main className="candidate">{problem ? <Problem>{problem}</Problem> : <p>Loading…</p>}</main>

  const reload = async () => { await load(); onChange() }
  // Does something on the server, then shows the page as it now is, whether it worked or not.
  const then = (action) => async () => {
    try {
      await action()
    } finally {
      await reload()
    }
  }
  const actions = {
    invite: async () => { await then(() => api.invite(id))(); setTab('chat') },
    assess: then(() => api.assessChat(id)),
    retry: then(() => api.retryCheck(id)),
  }

  /** Opens the place where a rule's line was written, and draws over it. */
  function show(rule, source) {
    setActive(rule)
    setTab(source)
    setStroke({ rule, count: (stroke?.count ?? 0) + 1 })
  }

  /** A rule was clicked in the list. Beside the CV its line is drawn at once; on a phone the reason is read first. */
  function pick(rule) {
    setActive(rule)
    if (rule === null || phone) return
    const { source = 'cv', conflict } = candidate.results[rule]
    if (conflict) return
    // While the chat is being read, the answer to this rule is shown there. Otherwise the line in the CV.
    if (tab === 'chat' && said(candidate.results[rule], 'chat')?.quote) show(rule, 'chat')
    else if (source === 'cv' && marked.has(rule)) show(rule, 'cv')
  }

  /** A marked line was clicked: its rule opens. */
  function pickLine(rule) {
    setActive(rule)
    if (phone) setTab('rules')
    else showRule()
  }

  function goTo(place) {
    if (place === 'decision') return setFocus(focus + 1)
    if (place === 'conflict') {
      setActive(candidate.results.findIndex((result) => result.conflict))
      if (phone) setTab('rules')
      return showRule() // it may be open already, below the screen
    }
    setTab(place)
  }

  const shown = tab === 'rules' && !phone ? 'cv' : tab
  const checked = candidate.status === 'done'
  const rules = checked && (
    <>
      <Score candidate={candidate} onOpen={(rule) => { setActive(rule); showRule() }} />
      <Rules candidate={candidate} active={active} phone={phone} marked={shown === 'cv' ? marked : new Set()} onPick={pick} onShow={show}
        onSettle={async (ruleId, outcome, reason) => {
          await api.resolve(id, ruleId, outcome, reason, candidate.seen)
          await reload()
        }} />
    </>
  )
  const marks = { active, stroke, onPick: pickLine }
  const unread = <Unread candidate={candidate} onPaste={(text) => then(() => api.pasteText(id, text))()} />

  return (
    <main className="candidate">
      <Top candidate={candidate} people={people} place={shown} phone={phone} actions={actions} onPlace={goTo} onAsk={() => setAsking(true)} />
      {problem && <Problem>{problem}</Problem>}
      <div className={checked && !phone ? 'desk two' : 'desk'}>
        <div className="left">
          <Tabs tabs={phone && checked ? [['rules', 'Rules'], ...TABS] : TABS} open={shown === 'rules' && !checked ? 'cv' : shown} onOpen={setTab} />
          <div className="sheet" id="sheet" role="tabpanel" aria-labelledby={`tab-${shown}`} tabIndex={-1}>
            {shown === 'rules' && (rules || unread)}
            {shown === 'cv' && (checked ? <Cv candidate={candidate} {...marks} /> : unread)}
            {shown === 'chat' && <Conversation candidate={candidate} {...marks} inviting={canInvite(candidate)} onInvite={actions.invite} />}
            {shown === 'letter' && <Letter candidate={candidate} reload={reload} />}
            {shown === 'history' && <History entries={candidate.history} />}
          </div>
        </div>
        {!phone && rules && <div className="rules">{rules}</div>}
      </div>
      <DecisionBar candidate={candidate} focus={focus} onSave={async (choice, reason, keep) => {
        const answer = await api.decide(id, choice, reason, candidate.seen, keep)
        if (!answer.warning) await reload()
        return answer.warning
      }} />
      {asking && <AskWhy candidate={candidate} onClose={() => setAsking(false)} onAsked={load} />}
    </main>
  )
}
