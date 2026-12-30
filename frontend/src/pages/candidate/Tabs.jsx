/** A row of tabs. Left and right arrows move between them. */
export default function Tabs({ tabs, open, onOpen }) {
  function move(event) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    if (!step) return
    const at = tabs.findIndex(([key]) => key === open)
    const [key] = tabs[(at + step + tabs.length) % tabs.length]
    onOpen(key)
    event.currentTarget.querySelector(`#tab-${key}`)?.focus()
  }
  return (
    <div className="tabs" role="tablist" onKeyDown={move}>
      {tabs.map(([key, title]) => (
        <button type="button" role="tab" key={key} id={`tab-${key}`} aria-selected={key === open} aria-controls="sheet"
          tabIndex={key === open ? 0 : -1} onClick={() => onOpen(key)}>{title}</button>
      ))}
    </div>
  )
}
