// frontend/src/lib/board.js
//
// The board: every application grouped by who has the next move, and for each one a short
// label, a reason in plain words and a time. Display only, plain JS, so tests run it in Node.
import { applyHost, reasonLabel, sourceName } from '@/lib/stages'

// tone: call (yours, amber) · work (the agent) · new · talk · sent · off
export const GROUPS = [
  { key: 'call', label: 'Your call', tone: 'call', stages: ['ready_for_review', 'needs_you'] },
  { key: 'work', label: 'With the agent', tone: 'work', stages: ['preparing', 'queued'] },
  { key: 'talk', label: 'In talks', tone: 'talk', stages: ['offer', 'hiring_manager', 'technical_round', 'recruiter_screen'] },
  { key: 'new', label: 'New jobs', tone: 'new', stages: ['found'], tab: 'inbox' },
  { key: 'sent', label: 'Sent', tone: 'sent', stages: ['submitted'], tab: 'applied' },
  { key: 'off', label: 'Closed', tone: 'off', stages: ['rejected', 'withdrawn', 'skipped', 'failed'], tab: 'archive' },
]

const LABEL = {
  found: 'New', queued: 'Queued', preparing: 'Filling', ready_for_review: 'Review', submitted: 'Sent',
  recruiter_screen: 'Screen', technical_round: 'Technical', hiring_manager: 'Manager', offer: 'Offer',
  rejected: 'Rejected', withdrawn: 'Withdrawn', skipped: 'Skipped', failed: 'Failed',
}
const STUCK = { question: 'Question', captcha: 'CAPTCHA', login_required: 'Log in', job_closed: 'Closed?' }
export const flapOf = a => (a.stage === 'needs_you' ? STUCK[a.blocked_reason] || 'Stuck' : LABEL[a.stage] || a.stage)
export const toneOf = stage => (stage === 'failed' ? 'fail' : GROUPS.find(g => g.stages.includes(stage))?.tone || 'off')

const days = n => (n === 1 ? '1 day' : `${n} days`)

// Why this row is where it is, in one short line.
export function whyOf(a) {
  const form = a.apply_url && a.apply_url !== a.url ? applyHost(a.apply_url) : ''
  const d = a.days_in_stage
  switch (a.stage) {
    case 'ready_for_review': return 'Filled in, ready for you to check'
    case 'needs_you': return reasonLabel(a.blocked_reason) || 'Waiting for you'
    case 'preparing': return 'The agent is filling the form'
    case 'queued': return 'Waiting for its turn'
    case 'found': return form ? `Applies on ${form}, no login needed` : `Applies on ${sourceName(a.source)}`
    case 'submitted': return a.next_step_text || (a.stale ? `No reply in ${days(d)}, time to follow up` : d ? `No reply yet, sent ${days(d)} ago` : 'Sent today')
    case 'failed': return a.error_message || 'The application did not go through'
    case 'skipped': return 'You passed on this one'
    case 'rejected': return 'They said no'
    case 'withdrawn': return 'You withdrew'
    default: return a.next_step_text || (d ? `${days(d)} at this stage` : 'Moved here today')
  }
}

const WEEK = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const MONTH = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const two = n => String(n).padStart(2, '0')

// A board time: "09:41" today, "Tue" this week, "4 Nov" before that. '' for no date.
export function clock(at, now = new Date()) {
  const t = at ? new Date(at) : null
  if (!t || Number.isNaN(t.getTime())) return ''
  if (t.toDateString() === now.toDateString()) return `${two(t.getHours())}:${two(t.getMinutes())}`
  return Math.abs(now - t) < 6 * 864e5 ? WEEK[t.getDay()] : `${t.getDate()} ${MONTH[t.getMonth()]}`
}

export const groupsOf = rows => GROUPS.map(g => ({ ...g, rows: rows.filter(a => g.stages.includes(a.stage))
  .sort((a, b) => g.stages.indexOf(a.stage) - g.stages.indexOf(b.stage)) })).filter(g => g.rows.length)

// The trail: what has happened to one application, oldest first, ending where it is now.
// `app` is GET /api/applications/{id} (with its events); `fields` how many the agent filled.
const secs = (a, b) => Math.round((new Date(b) - new Date(a)) / 1000)
export const took = s => (s < 60 ? `${s}\u00a0s` : s < 3600 ? `${Math.round(s / 60)}\u00a0min` : '')
export function trailOf(app, fields = 0) {
  const out = [{ key: 'found', text: `Found on ${app.source ? sourceName(app.source) : 'the web'}`, at: app.found_at }]
  const score = app.fit !== undefined ? app.fit : app.ai_score
  if (score != null) out.push({ key: 'score', text: `Scored ${score}`, sub: app.ai_score_reason || app.fit_reason || '' })
  let began = null
  for (const e of (app.events || []).filter(e => e.kind === 'transition' && e.to_stage && e.to_stage !== 'found')) {
    const note = e.detail?.note || ''
    if (e.to_stage === 'preparing') { began = e.at; continue }
    if (e.to_stage === 'ready_for_review') {
      const s = began ? secs(began, e.at) : 0
      out.push({ key: `e${e.id}`, text: `Filled${fields ? ` ${fields} field${fields === 1 ? '' : 's'}` : ' in the form'}${s > 0 && took(s) ? ` in ${took(s)}` : ''}`, at: e.at })
      continue
    }
    const text = { queued: 'Queued', submitted: 'Sent', skipped: 'Skipped', failed: 'Did not go through', rejected: 'They said no', withdrawn: 'Withdrawn',
      recruiter_screen: 'Recruiter screen', technical_round: 'Technical round', hiring_manager: 'Hiring manager', offer: 'Offer' }[e.to_stage]
      || (e.to_stage === 'needs_you' ? `Stopped: ${(reasonLabel(e.detail?.reason) || 'needed you').toLowerCase()}` : e.to_stage)
    out.push({ key: `e${e.id}`, text, sub: note, at: e.at })
  }
  const now = { ready_for_review: ['Your call', 'Nothing is sent until you approve'], needs_you: ['Your call', reasonLabel(app.blocked_reason)],
    preparing: ['The agent is filling it in', ''], queued: null }[app.stage]
  if (now) out.push({ key: 'now', text: now[0], sub: now[1], now: true })
  else if (out.length) out[out.length - 1] = { ...out[out.length - 1], now: true }
  return out
}
