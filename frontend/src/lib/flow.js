// frontend/src/lib/flow.js
//
// Where sent applications ended up, as data for the flow chart on Insights: job sites on the
// left, what became of the applications on the right, one band per pair, as thick as its count.
// Plain JS, so tests run it in Node.
import { sourceName } from '@/lib/stages'

// Right-hand side, best news first. tone: the stage colour (applications.css .t-*).
export const ENDS = [
  { key: 'offer', label: 'Offer', tone: 'sent', stages: ['offer'] },
  { key: 'talk', label: 'In talks', tone: 'talk', stages: ['hiring_manager', 'technical_round', 'recruiter_screen'] },
  { key: 'wait', label: 'No reply yet', tone: 'work', stages: ['submitted'] },
  { key: 'no', label: 'They said no', tone: 'off', stages: ['rejected'] },
  { key: 'out', label: 'You withdrew', tone: 'off', stages: ['withdrawn'] },
]
export const SENT_STAGES = ENDS.flatMap(e => e.stages)
const MAX_SITES = 6

// {total, sites: [{key, label, n}], ends: [{key, label, tone, n}], links: [{site, end, n}]}
export function flowOf(apps) {
  const sent = apps.filter(a => SENT_STAGES.includes(a.stage))
  const n = new Map()
  for (const a of sent) { const k = (a.source || '').toLowerCase() || 'other'; n.set(k, (n.get(k) || 0) + 1) }
  const ranked = [...n.keys()].filter(k => k !== 'other').sort((a, b) => n.get(b) - n.get(a) || a.localeCompare(b))
  const own = new Set(ranked.length + (n.has('other') ? 1 : 0) > MAX_SITES ? ranked.slice(0, MAX_SITES - 1) : ranked)
  const siteOf = a => { const k = (a.source || '').toLowerCase(); return own.has(k) ? k : 'other' }
  const endOf = a => ENDS.find(e => e.stages.includes(a.stage)).key
  const count = pred => sent.filter(pred).length
  const sites = [...ranked.filter(k => own.has(k)), 'other'].map(k => ({ key: k, label: k === 'other' ? 'Other sites' : sourceName(k), n: count(a => siteOf(a) === k) })).filter(s => s.n)
  const ends = ENDS.map(({ key, label, tone }) => ({ key, label, tone, n: count(a => endOf(a) === key) })).filter(e => e.n)
  const links = sites.flatMap(s => ends.map(e => ({ site: s.key, end: e.key, n: count(a => siteOf(a) === s.key && endOf(a) === e.key) }))).filter(l => l.n)
  return { total: sent.length, sites, ends, links }
}

// Where everything is drawn, for a chart `w` wide with labels `lw` wide on each side.
const GAP = 18, NODE = 6, UNIT_MAX = 26, H_MIN = 180
export function layout(flow, w, lw) {
  const rows = Math.max(flow.sites.length, flow.ends.length, 1)
  const unit = Math.max(3, Math.min(UNIT_MAX, 260 / Math.max(1, flow.total)))
  const need = Math.max(flow.total * unit, 1) + (rows - 1) * GAP
  const h = Math.round(Math.max(H_MIN, need, rows * 40))
  const place = nodes => {
    const thick = nodes.reduce((s, x) => s + x.n * unit, 0)
    const gap = nodes.length > 1 ? (h - thick) / (nodes.length - 1) : 0
    let y = nodes.length > 1 ? 0 : (h - thick) / 2
    return new Map(nodes.map(x => { const at = { ...x, y, h: x.n * unit }; y += at.h + gap; return [x.key, at] }))
  }
  const sites = place(flow.sites), ends = place(flow.ends)
  const x0 = lw + NODE, x1 = w - lw - NODE, mid = (x0 + x1) / 2
  const used = { s: new Map(), e: new Map() }
  const links = flow.links.map(l => {
    const s = sites.get(l.site), e = ends.get(l.end), t = l.n * unit
    const a = s.y + (used.s.get(l.site) || 0), b = e.y + (used.e.get(l.end) || 0)
    used.s.set(l.site, (used.s.get(l.site) || 0) + t); used.e.set(l.end, (used.e.get(l.end) || 0) + t)
    return { ...l, tone: e.tone, d: `M${x0} ${a}C${mid} ${a} ${mid} ${b} ${x1} ${b}V${b + t}C${mid} ${b + t} ${mid} ${a + t} ${x0} ${a + t}Z` }
  })
  return { w, h, x0, x1, node: NODE, sites: [...sites.values()], ends: [...ends.values()], links }
}

// The same thing in words, for the line above the chart: all of it, or one side's entry.
const list = xs => (xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs.at(-1)}`)
export function say(flow, pick) {
  if (!pick) return `${flow.total} sent. Point at a site or a result to follow it.`
  const [side, key] = pick
  const me = (side === 'site' ? flow.sites : flow.ends).find(x => x.key === key)
  const parts = flow.links.filter(l => l[side] === key).map(l => side === 'site'
    ? `${l.n} ${flow.ends.find(e => e.key === l.end).label.toLowerCase()}` : `${l.n} from ${flow.sites.find(s => s.key === l.site).label}`)
  return side === 'site' ? `${me.label}: ${me.n} sent, ${list(parts)}.` : `${me.label}: ${list(parts)}.`
}
