// frontend/src/components/layout/LiveStrip.jsx
//
// What the agent is doing right now, in the top bar of every page: a line of words and a
// track of its steps with a marker at "now". Filling an application comes first (lib/agent),
// then a job search (lib/pipeline), then what waits for you, then nothing. It links to the
// place that shows more.
'use client'
import Link from 'next/link'
import { LEGS, useAgent } from '@/lib/agent'
import { usePipeline } from '@/lib/pipeline'

export default function LiveStrip() {
  const agent = useAgent()
  const pipe = usePipeline()
  let on = false, text = 'Agent is idle', href = '/', legs = [0, 0, 0, 0], at = 0, title = 'Nothing is running. Start a search on Today, or queue a job.'
  if (agent?.working) {
    const a = agent.working
    on = true
    text = `Filling ${a.company || a.title}`
    href = `/applications?view=all&job=${encodeURIComponent(a.job_id)}`
    legs = LEGS.map((_, i) => (i < agent.step ? 1 : i === agent.step ? 0.5 : 0))
    at = (agent.step + 0.5) / LEGS.length
    title = `${a.title}: step ${agent.step + 1} of ${LEGS.length}, ${LEGS[agent.step].toLowerCase()}`
  } else if (pipe?.running) {
    const ph = (pipe.phases || []).filter(p => p.status !== 'skipped')
    on = true
    text = pipe.cancelled ? 'Stopping the search' : pipe.current || 'Searching for jobs'
    legs = ph.length ? ph.map(p => (['done', 'failed'].includes(p.status) ? 1 : p.status === 'running' ? (p.total ? p.done / p.total : 0.5) : 0)) : legs
    at = ph.length ? legs.reduce((s, x) => s + x, 0) / legs.length : (pipe.percent || 0) / 100
    title = `${pipe.percent}% done, ${pipe.found} found so far`
  } else if (agent?.calls) {
    text = `Idle, ${agent.calls} waiting on you`
    href = '/applications?view=all'
    title = 'The agent has nothing to do until you decide'
  }
  return (
    <Link href={href} className={`strip ${on ? 'on' : ''}`} title={title} data-live-strip={on ? 'on' : 'idle'}>
      <span className="strip-t" role="status">{text}</span>
      <span className="track" aria-hidden="true">
        {legs.map((x, i) => <i key={i} className={x >= 1 ? 'done' : ''}><b style={{ transform: `scaleX(${x})` }} /></i>)}
        {on && <em style={{ transform: `translateX(${Math.min(97, Math.max(3, at * 100))}%)` }} />}
      </span>
    </Link>
  )
}
