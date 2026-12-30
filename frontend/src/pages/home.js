// The waiting list as one row per job: how many people are at each kind of next step, and who is first.
export const COLUMNS = [
  { key: 'invite', title: 'To invite', is: /^invite to chat/ },
  { key: 'decide', title: 'To decide', is: /decision|differ|assess/ },
  { key: 'send', title: 'To send', is: /offer|rejection/ },
  { key: 'fix', title: 'To sort out', is: /./ }, // an unreadable CV, a failed check, someone who asked for a person
]

export function rows({ jobs, waiting }) {
  const listed = jobs.map((job) => {
    const items = waiting.filter((item) => item.job_id === job.id)
    const row = { ...job, todo: items.find((item) => !item.who)?.what } // about the job itself: its rules
    for (const { key } of COLUMNS) row[key] = []
    for (const item of items) if (item.who) row[COLUMNS.find((column) => column.is.test(item.what)).key].push(item)
    return row
  })
  // Jobs that need someone come first. Otherwise the newest is on top, as the server sends them.
  return [...listed.filter((row) => waitingIn(row)), ...listed.filter((row) => !waitingIn(row))]
}

const waitingIn = (row) => row.todo || COLUMNS.some(({ key }) => row[key].length)
