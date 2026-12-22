// tests/fixtures/board_check.mjs - run by tests/test_board.py against copies of lib/board.js, lib/stages.js, lib/sound.js
import assert from 'node:assert/strict'
import { STAGE_KEYS } from './stages.mjs'
import { GROUPS, clock, flapOf, groupsOf, took, trailOf, whyOf } from './board.mjs'
import { NOTES } from './sound.mjs'
import { flowOf, layout, say } from './flow.mjs'

// every stage is in exactly one group, and yours comes first
assert.deepEqual(GROUPS.flatMap(g => g.stages).sort(), [...STAGE_KEYS].sort())
assert.equal(GROUPS[0].key, 'call')

const a = (stage, more = {}) => ({ job_id: stage, stage, title: 'T', company: 'C', source: 'linkedin', url: 'https://x/1', days_in_stage: 0, ...more })
const groups = groupsOf([a('submitted'), a('found'), a('needs_you'), a('ready_for_review'), a('offer'), a('technical_round')])
assert.deepEqual(groups.map(g => g.key), ['call', 'talk', 'new', 'sent'], 'empty groups are left out')
assert.deepEqual(groups[0].rows.map(r => r.stage), ['ready_for_review', 'needs_you'])
assert.deepEqual(groups[1].rows.map(r => r.stage), ['offer', 'technical_round'], 'furthest along first')

// a label and a reason for every stage; a label fits its flap
for (const s of STAGE_KEYS) { assert.ok(flapOf(a(s)).length <= 9, s); assert.ok(whyOf(a(s)).length > 5, s) }
assert.equal(flapOf(a('needs_you', { blocked_reason: 'question' })), 'Question')
assert.equal(whyOf(a('found', { apply_url: 'https://jobs.lever.co/x/1' })), 'Applies on lever, no login needed')
assert.equal(whyOf(a('submitted', { days_in_stage: 9, stale: true })), 'No reply in 9 days, time to follow up')
assert.equal(whyOf(a('submitted', { days_in_stage: 1 })), 'No reply yet, sent 1 day ago')
assert.equal(whyOf(a('technical_round', { next_step_text: 'Call on Friday' })), 'Call on Friday')

// times
const now = new Date('2026-12-22T15:00:00')
assert.equal(clock('2026-12-22T09:05:00', now), '09:05')
assert.equal(clock('2026-12-20T09:05:00', now), 'Sun')
assert.equal(clock('2026-11-04T09:05:00', now), '4 Nov')
assert.equal(clock('', now), ''); assert.equal(clock('nonsense', now), '')
assert.equal(took(38), '38\u00a0s'); assert.equal(took(125), '2\u00a0min')

// the trail says only what the events say, and ends where the application is
const ev = (id, to_stage, at, detail = {}) => ({ id, kind: 'transition', to_stage, at, detail })
const app = a('ready_for_review', { fit: 88, found_at: '2026-12-22T09:00:00', events: [ev(1, 'queued', '2026-12-22T09:01:00'), ev(2, 'preparing', '2026-12-22T09:02:00'), ev(3, 'ready_for_review', '2026-12-22T09:02:38')] })
assert.deepEqual(trailOf(app, 14).map(t => t.text), ['Found on LinkedIn', 'Scored 88', 'Queued', 'Filled 14 fields in 38\u00a0s', 'Your call'])
assert.deepEqual(trailOf(app, 14).filter(t => t.now).map(t => t.text), ['Your call'])
const bare = trailOf(a('submitted', { events: [ev(1, 'submitted', '2026-12-22T10:00:00')] }))
assert.deepEqual(bare.map(t => [t.text, !!t.now]), [['Found on LinkedIn', false], ['Sent', true]], 'no score, no score line; the last thing is now')

// every cue is short and quiet
for (const [name, notes] of Object.entries(NOTES)) for (const [, at, len, loud] of notes) { assert.ok(at + len <= 0.6, name); assert.ok(loud <= 0.1, name) }
// the flow chart: every sent application once, small sites folded together, bands inside the chart
const f = (source, stage, n) => Array.from({ length: n }, () => ({ source, stage }))
const flow = flowOf([...f('linkedin', 'submitted', 3), ...f('LinkedIn', 'offer', 1), ...f('naukri', 'rejected', 2), ...f('', 'submitted', 1), ...f('linkedin', 'found', 9), ...f('x', 'skipped', 4)])
assert.equal(flow.total, 7, 'jobs that were never sent are left out')
assert.deepEqual(flow.sites.map(s => [s.label, s.n]), [['LinkedIn', 4], ['Naukri', 2], ['Other sites', 1]])
assert.deepEqual(flow.ends.map(e => [e.key, e.n]), [['offer', 1], ['wait', 4], ['no', 2]])
assert.equal(flow.links.reduce((s, l) => s + l.n, 0), flow.total)
assert.equal(say(flow, ['site', 'linkedin']), 'LinkedIn: 4 sent, 1 offer and 3 no reply yet.')
assert.equal(say(flow, ['end', 'no']), 'They said no: 2 from Naukri.')
const many = flowOf('abcdefghij'.split('').flatMap((s, i) => f(s, 'submitted', 10 - i)))
assert.equal(many.sites.length, 6); assert.equal(many.sites.at(-1).label, 'Other sites'); assert.equal(many.sites.reduce((s, x) => s + x.n, 0), many.total)
for (const w of [330, 960]) { const g = layout(many, w, 100); for (const x of [...g.sites, ...g.ends]) assert.ok(x.y >= -0.01 && x.y + x.h <= g.h + 0.01, `${x.label} fits at ${w}`) }
console.log('ALL BOARD CHECKS PASSED')
