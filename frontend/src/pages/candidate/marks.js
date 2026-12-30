// Finding the proof lines in a text, and cutting the text so they can be highlighted.

/** Where `quote` is in `text`, ignoring spaces and line breaks, as the server does. Null if it is not there. */
export function locate(quote, text) {
  if (!quote || !text) return null
  const solid = Array.from({ length: text.length }, (_, i) => i).filter((i) => /\S/.test(text[i]))
  const wanted = quote.replace(/\s/g, '')
  const start = solid.map((i) => text[i]).join('').indexOf(wanted)
  if (start < 0) return null
  return { start: solid[start], end: solid[start + wanted.length - 1] + 1 }
}

/** What the CV alone, or the chat alone, said about a rule. */
export const said = (result, source) => result[source] ?? (result.source === source ? result : null)

/** One mark per rule whose proof is in this text: { rule, outcome, settled, start, end }. `rule` is its place in the list.
    Once the manager settled a rule, its line shows what they settled, not what the CV or the chat alone said. */
export function marksIn(text, results, source, message) {
  return results.flatMap((result, rule) => {
    const part = said(result, source)
    // A short answer such as "no" can be inside another answer, so the proof is looked for only where it was said.
    const elsewhere = message && part?.message_id && part.message_id !== message
    const place = part && !elsewhere && locate(part.quote, text)
    const settled = result.source === 'manager'
    return place ? [{ rule, outcome: settled ? result.outcome : part.outcome, settled, ...place }] : []
  })
}

/** The text line by line. Each line is cut into pieces that know which rules they prove (`on`). */
export function cut(text, marks) {
  const drawn = {} // how many pieces of each mark came before, so that the pen draws them in order
  let at = 0
  return text.split('\n').map((line) => {
    const start = at
    const end = at + line.length
    at = end + 1
    const here = marks.filter((mark) => mark.start < end && mark.end > start)
    const edges = new Set([start, end])
    for (const mark of here) edges.add(Math.max(mark.start, start)).add(Math.min(mark.end, end))
    const cuts = [...edges].sort((a, b) => a - b)
    const pieces = cuts.slice(1).map((to, i) => {
      const on = here.filter((mark) => mark.start < to && mark.end > cuts[i])
      const order = {}
      for (const { rule } of on) order[rule] = drawn[rule] = (drawn[rule] ?? -1) + 1
      return { text: text.slice(cuts[i], to), on, order }
    })
    return { line, pieces, starts: marks.filter((mark) => mark.start >= start && mark.start < end) }
  })
}
