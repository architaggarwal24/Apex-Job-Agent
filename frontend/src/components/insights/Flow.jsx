// frontend/src/components/insights/Flow.jsx
//
// Where your applications went: job sites on the left, what became of them on the right.
// Point at a site or a result (or tab to it, or tap it) and everything not connected to it
// fades, while the line above says it in words. "Show as a table" has the same numbers.
'use client'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '@/lib/api'
import { SENT_STAGES, flowOf, layout, say } from '@/lib/flow'
import { SkeletonRows } from '@/components/layout/Skeleton'

export default function Flow() {
  const [apps, setApps] = useState(null)
  const [w, setW] = useState(0)
  const [over, setOver] = useState(null)          // [side, key] under the pointer or focused
  const [held, setHeld] = useState(null)          // the one tapped or clicked
  const box = useRef(null)
  useEffect(() => { api(`/api/applications?stage=${SENT_STAGES.join(',')}&limit=2000`).then(setApps).catch(() => setApps([])) }, [])
  const flow = useMemo(() => (apps ? flowOf(apps) : null), [apps])
  useEffect(() => {
    if (!box.current) return undefined
    const ro = new ResizeObserver(([e]) => setW(Math.round(e.contentRect.width)))
    ro.observe(box.current)
    return () => ro.disconnect()
  }, [flow?.total])
  if (!flow) return <SkeletonRows n={3} label="Loading where your applications went" />
  if (!flow.total) return <p className="m">Nothing has been sent yet. Once applications go out, this shows which job sites lead somewhere.</p>
  const pick = over || held
  const g = w ? layout(flow, w, w < 520 ? 104 : 168) : null
  const lit = (side, key) => !pick || (pick[0] === side ? pick[1] === key : flow.links.some(l => l[pick[0]] === pick[1] && l[side] === key))
  const node = (side, x) => {
    const left = side === 'site'
    const nx = left ? g.x0 - g.node : g.x1
    return (
      <g key={x.key} className={`fl-n ${left ? '' : `t-${x.tone}`} ${lit(side, x.key) ? '' : 'dim'}`} tabIndex={0} aria-pressed={held?.[0] === side && held?.[1] === x.key}
         aria-label={say(flow, [side, x.key])} onPointerEnter={() => setOver([side, x.key])} onPointerLeave={() => setOver(null)} onFocus={() => setOver([side, x.key])} onBlur={() => setOver(null)}
         onClick={() => setHeld(h => (h?.[0] === side && h?.[1] === x.key ? null : [side, x.key]))}
         role="button" onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setHeld([side, x.key]) } if (e.key === 'Escape') setHeld(null) }}>
        <rect className="fl-hit" x={left ? 0 : g.x1} y={x.y + x.h / 2 - Math.max(22, x.h / 2)} width={g.x0} height={Math.max(44, x.h)} />
        <rect className="fl-bar" x={nx} y={x.y} width={g.node} height={Math.max(2, x.h)} rx="2" />
        <text x={left ? nx - 10 : nx + g.node + 10} y={x.y + x.h / 2} textAnchor={left ? 'end' : 'start'} dominantBaseline="central">
          {left && <tspan className="fl-c">{x.n}  </tspan>}{x.label}{!left && <tspan className="fl-c">  {x.n}</tspan>}</text>
      </g>)
  }
  return (
    <div className="fl">
      <p className="fl-say" aria-live="polite">{say(flow, pick)}</p>
      <div ref={box}>{g && (
        <svg width={g.w} height={g.h + 28} viewBox={`0 -14 ${g.w} ${g.h + 28}`} role="group" aria-label="Job sites and what became of the applications sent there">
          {g.links.map(l => <path key={`${l.site}-${l.end}`} className={`fl-l t-${l.tone} ${!pick ? '' : l[pick[0]] === pick[1] ? 'hot' : 'dim'}`} d={l.d} />)}
          {g.sites.map(x => node('site', x))}{g.ends.map(x => node('end', x))}
        </svg>)}</div>
      <details className="fl-t"><summary>Show as a table</summary>
        <div className="scroll-x"><table><thead><tr><th>Job site</th>{flow.ends.map(e => <th key={e.key}>{e.label}</th>)}<th>Sent</th></tr></thead>
          <tbody>{flow.sites.map(s => <tr key={s.key}><td>{s.label}</td>{flow.ends.map(e => <td key={e.key}>{flow.links.find(l => l.site === s.key && l.end === e.key)?.n || 0}</td>)}<td>{s.n}</td></tr>)}</tbody></table></div>
      </details>
    </div>
  )
}
