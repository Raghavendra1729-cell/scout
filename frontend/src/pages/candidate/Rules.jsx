import { css, OUTCOMES } from '../../ui.jsx'
import { said } from './marks.js'
import { Redacted } from './Marked.jsx'
import Settle from './Settle.jsx'

const FROM = { cv: 'In the CV', chat: 'In the chat' }

const Result = ({ outcome }) => <span className={`pen ${css(outcome)}`}>{OUTCOMES[outcome]}</span>

/** Their own words, highlighted. Clicking shows them where they were written. */
function Line({ part, source, onShow }) {
  if (!part?.quote) return null
  return (
    <p className="proof">
      <q className={`pen ${css(part.outcome)}`}><Redacted text={part.quote.replace(/\s*\n\s*/g, '\n')} /></q>{' '}
      <button type="button" className="plain" onClick={() => onShow(source)}>{FROM[source]}</button>
    </p>
  )
}

function Missing({ result, chat, decided }) {
  if (result.source === 'manager') return null
  const asked = chat?.status === 'assessed' && result.chat
  return (
    <p className="hint">
      {asked ? 'Neither the CV nor the chat has a line that shows this.' : 'No line in the CV shows this.'}
      {!chat && !decided && ' Scout can ask about it in the chat.'}
    </p>
  )
}

function Detail({ result, chat, decided, phone, marked, onShow, onSettle }) {
  const { source = 'cv' } = result
  if (result.conflict) {
    return (
      <>
        <p>{result.reason}</p>
        {['cv', 'chat'].map((from) => <Line key={from} part={result[from]} source={from} onShow={onShow} />)}
        <Settle onSave={onSettle} />
      </>
    )
  }
  // Beside the CV the line is already marked there. It is repeated only when it cannot be seen from here.
  const repeat = source === 'chat' || phone || !marked
  return (
    <>
      <p><Redacted text={result.reason} /></p>
      {source === 'manager' && <p className="hint">Settled by the manager.</p>}
      {result.quote ? repeat && <Line part={said(result, source) ?? result} source={source} onShow={onShow} /> : <Missing result={result} chat={chat} decided={decided} />}
      {result.flag && <p className="note"><Redacted text={result.flag} /></p>}
      {result.differs && (
        <div className="note">
          <p>The chat gives different details: {result.chat.quote ? <q>{result.chat.quote}</q> : <Redacted text={result.chat.reason} />}</p>
          {result.chat.quote && <p><Redacted text={result.chat.reason} /></p>}
          {!decided && (
            <details>
              <summary>Checked it? Settle it here</summary>
              <Settle onSave={onSettle} />
            </details>
          )}
        </div>
      )}
      {result.kept_from && <p className="hint">Kept from the check for rules version {result.kept_from}: the wording of the rule did not change.</p>}
    </>
  )
}

const GROUPS = [['must', 'Must have'], ['good', 'Good to have']]

/** One line per rule. The open one shows the reason, and its line is marked on the CV. */
export default function Rules({ candidate, active, phone, marked, onPick, onShow, onSettle }) {
  const { results, to_ask: toAsk = [], chat, decisions = [] } = candidate
  const listed = results.map((result, index) => ({ result, index }))
  return (
    <>
      {GROUPS.map(([kind, title]) => {
        const rules = listed.filter(({ result }) => result.kind === kind)
        if (!rules.length) return null
        const met = rules.filter(({ result }) => result.outcome === 'met').length
        return (
          <section key={kind}>
            <h2>{title} <span>{met} of {rules.length} met</span></h2>
            <ul className="rule-lines">
              {rules.map(({ result, index }) => {
                const open = index === active
                return (
                  <li key={result.rule} className={open ? 'open' : undefined}>
                    <button type="button" className="rule-line" aria-expanded={open} onClick={() => onPick(open ? null : index)}>
                      <span className="number">{index + 1}</span>
                      <span className="words">{result.rule}</span>
                      <Result outcome={result.outcome} />
                    </button>
                    {open && (
                      <div className="rule-detail">
                        <Detail result={result} chat={chat} decided={decisions.length > 0} phone={phone} marked={marked.has(index)} onShow={(source) => onShow(index, source)}
                          onSettle={(outcome, reason) => onSettle(result.rule_id, outcome, reason)} />
                      </div>
                    )}
                  </li>
                )
              })}
            </ul>
          </section>
        )
      })}
      {toAsk.length > 0 && (
        <section>
          <h2>{decisions.length ? 'Never asked' : 'To ask in the chat'}</h2>
          <ul className="to-ask">
            {toAsk.map((item) => (
              <li key={item.rule}>{item.rule}<span className="hint">{item.kind === 'must' ? 'Must have. ' : 'Good to have. '}{item.question}</span></li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}
