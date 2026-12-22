// frontend/src/app/page.jsx
//
// Today: what needs you now, on one screen. It replaces the old Dashboard (and its redirect to
// the backend's first-run /setup page - the get-started checklist here covers what /setup did).
//
//   the headline    what the day comes down to ("3 applications need your call"), and the way in
//   counts          inbox · needs you · ready to review · interviews in the next 48 h · follow-ups
//                   due: one line, each a link into Applications filtered to exactly those cards
//   your call       the jobs that need you and the ones ready to review, as rows of the board
//   follow-ups due  with the draft, Copy, Done, Snooze               (/api/follow-ups/*)
//   the agent       running / paused, the countdown to the next apply, today's budget,
//                   pause / resume (owner only)                       (/api/queue/*)
//   search          run the job search (owner only)                   (/api/pipeline/*)
//   get started     the setup steps until every one is done              (GET /api/setup/checklist)
// Everything is read live from those endpoints; stage changes stream in (/api/events/stream).
'use client'
import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { api, send } from '@/lib/api'
import { cancelSearch as cancelSearchReq, startSearch, useOnSearchFinished, usePipeline } from '@/lib/pipeline'
import { SearchSteps } from '@/components/layout/SearchProgress'
import { byScore, fitOf, nextStepWithin } from '@/lib/filters'
import { INTERVIEW_STAGES, TODAY_LINKS, budget, countdown } from '@/lib/insights'
import { clock, flapOf, toneOf, whyOf } from '@/lib/board'
import { copyText, useLiveEvents } from '@/lib/live'
import { OWNER_ONLY, useMe } from '@/lib/me'
import { Pause, Play, Search, X } from '@/components/icons'
import Flap from '@/components/ui/Flap'
import Steps from '@/components/ui/Steps'
import Toast from '@/components/ui/Toast'
import { SkeletonRows } from '@/components/layout/Skeleton'

const KIND = { check_in: 'Check in', thank_you: 'Thank you', status_ask: 'Ask for news' }

// One figure of the day: how many, and of what. It opens exactly those cards.
function Count({ n, label, href, tone, hint }) {
  return (
    <Link className={`tl ${n ? '' : 'none'} ${tone && n ? `t-${tone}` : ''}`} href={href} data-count={label} title={hint}>
      <b>{n ?? '–'}</b><span>{tone && n ? <i className="sq" aria-hidden="true" /> : null}{label}</span>
    </Link>
  )
}

// The jobs that wait on you: the ones ready to review and the blocked ones (with why).
function Waiting({ apps }) {
  if (apps === null) return <SkeletonRows n={3} label="Loading what waits on you" />
  const review = apps.filter(a => a.stage === 'ready_for_review').sort(byScore)
  const blocked = apps.filter(a => a.stage === 'needs_you').sort(byScore)
  if (!blocked.length && !review.length) return <p className="calm">Nothing. When the agent has filled in an application or gets stuck on one, it stops and asks you here.</p>
  const row = (a, href) => (
    <Link key={a.job_id} className={`brow t-${toneOf(a.stage)}`} href={href} data-waiting={a.job_id}>
      <span className="b-fit">{fitOf(a) ?? '–'}</span>
      <span className="b-main"><b>{a.title}</b><small>{a.company}{a.location ? `, ${a.location}` : ''}</small></span>
      <span className="b-why">{whyOf(a)}</span>
      <Flap id={a.job_id} tone={toneOf(a.stage)}>{flapOf(a)}</Flap>
      <time className="b-time">{clock(a.stage_entered_at || a.found_at)}</time>
    </Link>)
  return (
    <div className="rows">
      {review.map(a => row(a, TODAY_LINKS.ready_for_review))}
      {blocked.map(a => row(a, `/applications?needs_you=1&job=${encodeURIComponent(a.job_id)}`))}
    </div>
  )
}

function FollowUps({ items, reload, flash }) {
  const [busy, setBusy] = useState(0)
  const act = async (f, path, body, label) => {
    setBusy(f.id)
    try { await send(`/api/follow-ups/${f.id}/${path}`, 'POST', body); flash(true, label) } catch (e) { flash(false, e.message) }
    setBusy(0); reload()
  }
  if (items === null) return <SkeletonRows n={2} label="Loading follow-ups" />
  if (!items.length) return <p className="calm">None due. After an application goes out, the reminders to write show up here with a draft.</p>
  return items.map(f => (
    <div key={f.id} className="fu" data-follow-up={f.id}>
      <div className="row">
        <b>{KIND[f.kind] || f.kind}</b>
        <Link className="link-btn" href={`/applications?job=${encodeURIComponent(f.job_id)}`}>{f.title}, {f.company}</Link>
        <span className="m">due {clock(f.status === 'snoozed' ? f.snoozed_until : f.due_at)}</span>
      </div>
      <pre className="pn-draft">{f.draft_text || 'No draft yet. Write your own message.'}</pre>
      <div className="row">
        <button className="btn sm" disabled={!f.draft_text} onClick={async () => { const ok = await copyText(f.draft_text); flash(ok, ok ? 'Draft copied' : 'Could not copy') }}>Copy</button>
        <button className="btn sm primary" disabled={busy === f.id} onClick={() => act(f, 'done', undefined, 'Marked done')}>Done</button>
        <select className="in" style={{ width: 'auto' }} value="" disabled={busy === f.id} aria-label={`Snooze ${f.title}`}
                onChange={e => e.target.value && act(f, 'snooze', { days: Number(e.target.value) }, `Snoozed for ${e.target.value} day(s)`)}>
          <option value="">Snooze…</option><option value="1">1 day</option><option value="3">3 days</option><option value="7">7 days</option>
        </select>
      </div>
    </div>))
}

function Queue({ owner, flash }) {
  const [q, setQ] = useState(null)
  const [now, setNow] = useState(() => new Date())
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => api('/api/queue/status').then(setQ).catch(e => flash(false, e.message)), [])
  useEffect(() => { load(); const t = setInterval(load, 10000); return () => clearInterval(t) }, [load])
  useEffect(() => { const t = setInterval(() => setNow(new Date()), 1000); return () => clearInterval(t) }, [])
  const toggle = async () => {
    setBusy(true)
    try { setQ(await send(`/api/queue/${q.paused ? 'resume' : 'pause'}`, 'POST')); flash(true, q.paused ? 'Queue resumed' : 'Queue paused') } catch (e) { flash(false, e.message) }
    setBusy(false)
  }
  if (!q) return <SkeletonRows n={2} label="Loading the queue" />
  const b = budget(q.applied_today, q.daily_limit)
  const state = !q.running ? ['stopped', 'fail', 'Stopped'] : q.paused ? ['paused', 'off', 'Paused'] : q.current_job ? ['working', 'work', 'Filling'] : ['running', 'sent', 'Running']
  const next = q.paused ? 'Paused' : q.current_job ? 'Working on one now' : !q.queue_length ? 'Nothing queued'
    : q.next_at ? countdown(q.next_at, now) : 'now'
  return (
    <>
      <div className="ag">
        <div><small>Next application</small><b className={q.next_at && !q.paused && !q.current_job && q.queue_length ? 'num' : ''} data-next-apply>{next}</b></div>
        <span data-queue-state={state[0]}><Flap tone={state[1]} live={state[0] === 'working'}>{state[2]}</Flap></span>
      </div>
      {q.current_job && <p className="m">{q.current_job.title}, {q.current_job.company}</p>}
      <div className="budget" title="Applied today against the daily limit">
        <div className="row"><span className="m">Sent</span><span className="spacer" /><b data-budget>{b.text}</b></div>
        {b.pct !== null && <div className={`budget-bar ${b.full ? 'full' : ''}`}><i style={{ transform: `scaleX(${b.pct / 100})` }} /></div>}
      </div>
      <div className="row"><span className="m">{q.queue_length ? `${q.queue_length} in the queue` : 'The queue is empty'}</span><span className="spacer" />
        <button className="btn" disabled={!owner || busy} title={owner ? '' : OWNER_ONLY} onClick={toggle}>{q.paused ? <Play className="ic" /> : <Pause className="ic" />}{q.paused ? 'Resume' : 'Pause'}</button></div>
      {!owner && <div className="hint">{OWNER_ONLY} The queue runs the owner's browser.</div>}
    </>
  )
}

function SearchPrefs({ item, reload, flash }) {
  const [titles, setTitles] = useState((item.titles || []).join(', '))
  const [places, setPlaces] = useState((item.locations || []).join(', '))
  const split = s => s.split(',').map(x => x.trim()).filter(Boolean)
  const save = async () => {
    try { await send('/api/search-prefs', 'POST', { positions: split(titles), locations: split(places) }); flash(true, 'Search preferences saved'); reload() }
    catch (e) { flash(false, e.message) }
  }
  return (
    <div className="grid2">
      <input className="in" placeholder="Job titles, e.g. AI Engineer, Backend Engineer" value={titles} onChange={e => setTitles(e.target.value)} aria-label="Job titles" />
      <input className="in" placeholder="Locations, e.g. Bangalore, Remote" value={places} onChange={e => setPlaces(e.target.value)} aria-label="Locations" />
      <div className="row"><button className="btn primary" disabled={!split(titles).length || !split(places).length} onClick={save}>Save</button></div>
    </div>
  )
}

// The answers most application forms ask and only you know, edited in place (POST /api/profile).
const KEY_FIELDS = [
  ['current_ctc_lpa', 'Current CTC (LPA)', 'number', '0 if not working'],
  ['expected_ctc_lpa', 'Expected CTC (LPA)', 'number', 'e.g. 12'],
  ['notice_period_days', 'Notice period (days)', 'number', '0 = can join now'],
  ['location_city', 'City you live in', 'text', 'e.g. Bengaluru'],
  ['experience_years', 'Years of experience', 'number', 'e.g. 3.5'],
  ['willing_to_relocate', 'Willing to relocate', 'select', ''],
]

function KeyAnswers({ item, reload, flash, owner }) {
  const [v, setV] = useState(() => ({ ...item.values }))
  const [busy, setBusy] = useState(false)
  const save = async () => {
    setBusy(true)
    try {
      const body = Object.fromEntries(Object.entries(v).map(([k, x]) => [k, String(x ?? '').trim()]))
      if (body.notice_period_days !== '') body.notice_period_label = Number(body.notice_period_days) === 0 ? 'Immediate' : `${body.notice_period_days} days`
      await send('/api/profile', 'POST', body); flash(true, 'Saved. Forms that ask these get your answers.'); reload()
    } catch (e) { flash(false, e.message) }
    setBusy(false)
  }
  return (
    <div className="key-answers">
      {KEY_FIELDS.map(([k, label, type, ph]) => (
        <div key={k} className="fg">
          <label htmlFor={`ka-${k}`}>{label}</label>
          {type === 'select'
            ? <select id={`ka-${k}`} className="in" value={v[k] || 'Yes'} onChange={e => setV({ ...v, [k]: e.target.value })}><option>Yes</option><option>No</option></select>
            : <input id={`ka-${k}`} className="in" type={type} min={type === 'number' ? 0 : undefined} step="any" placeholder={ph} value={v[k] ?? ''}
                     onChange={e => setV({ ...v, [k]: e.target.value })} />}
        </div>))}
      <div className="row"><button className="btn primary" disabled={!owner || busy} title={owner ? '' : OWNER_ONLY} onClick={save}>{busy ? 'Saving' : 'Save'}</button>
        <span className="m">Used to fill salary, notice and location questions. Change them any time in Profile.</span></div>
    </div>
  )
}

// The setup checklist as steps: the first one still to do is open.
function Checklist({ data, reload, owner, runSearch, flash }) {
  const body = i => {
    if (i.key === 'search_prefs' && !i.done) return <SearchPrefs item={i} reload={reload} flash={flash} />
    if (i.key === 'key_answers' && !i.done) return <KeyAnswers item={i} reload={reload} flash={flash} owner={owner} />
    if (i.key === 'search' && !i.done) return <button className="btn primary" disabled={!owner} title={owner ? '' : OWNER_ONLY} onClick={() => runSearch(false)}>Run search</button>
    return !i.done && i.href ? <Link className="btn primary" href={i.href}>{GO[i.key] || 'Open it'}</Link> : null
  }
  return (
    <section className="sec setup" aria-label="Set up Apex">
      <h2>Set up Apex</h2>
      <Steps label="Setup" steps={data.items.map(i => ({ key: i.key, title: i.label, note: i.detail, done: i.done, optional: i.optional, body: body(i) }))} />
    </section>
  )
}
const GO = { resume: 'Upload it in Profile', profile: 'Open Profile', llm: 'Open AI providers', login: 'Open job-site logins' }

export default function Today() {
  const me = useMe()
  const owner = !!me?.owner
  const [apps, setApps] = useState(null)
  const [due, setDue] = useState(null)
  const [list, setList] = useState(null)
  const [status, setStatus] = useState(null)
  const [questions, setQuestions] = useState(null)
  const [msg, setMsg] = useState(null)
  const [running, setRunning] = useState(false)
  const flash = (ok, text) => setMsg({ ok, text })
  useEffect(() => { if (!msg) return undefined; const t = setTimeout(() => setMsg(null), 6000); return () => clearTimeout(t) }, [msg])

  const loadApps = useCallback(() => api('/api/applications?limit=2000').then(setApps).catch(() => setApps([])), [])
  const loadDue = useCallback(() => api('/api/follow-ups/due').then(setDue).catch(() => setDue([])), [])
  const loadList = useCallback(() => api('/api/setup/checklist').then(setList).catch(() => {}), [])
  const loadQuestions = useCallback(() => api('/api/questions').then(d => setQuestions(d.items.length)).catch(() => setQuestions(0)), [])
  useEffect(() => {
    loadApps(); loadDue(); loadList(); loadQuestions(); api('/api/status').then(setStatus).catch(() => {})
    const t = setInterval(() => { loadDue(); loadList() }, 30000)
    return () => clearInterval(t)
  }, [loadApps, loadDue, loadList])
  useLiveEvents(() => { loadApps(); loadDue(); loadQuestions() })

  const search = usePipeline()
  const searching = !!search?.running
  const onFinished = useCallback(() => { loadList(); loadApps() }, [loadList, loadApps])
  useOnSearchFinished(onFinished)
  const runSearch = async quick => {
    setRunning(true)
    try { await startSearch(quick) }
    catch (e) { flash(false, e.status === 403 ? 'Only the owner account can run the search' : e.message) }
    setRunning(false)
  }
  const cancelSearch = async () => {
    try { await cancelSearchReq(); flash(true, 'Stopping once the current step is done') } catch (e) { flash(false, e.message) }
  }

  const now = new Date()
  const count = pred => (apps ? apps.filter(pred).length : null)
  const counts = {
    inbox: count(a => a.stage === 'found'),
    needs_you: count(a => a.stage === 'needs_you'),
    ready: count(a => a.stage === 'ready_for_review'),
    interviews: count(a => INTERVIEW_STAGES.includes(a.stage) && nextStepWithin(a.next_step_at, 48, now)),
    follow_ups: due ? new Set(due.map(f => f.job_id)).size : null,
  }
  const hour = now.getHours()
  const calls = (counts.needs_you || 0) + (counts.ready || 0)
  const settingUp = !!list && !list.complete
  const brandNew = settingUp && apps !== null && !apps.length
  const headline = apps === null ? 'Looking at your applications' : brandNew ? 'Set up Apex, then let it search'
    : calls ? `${calls} application${calls === 1 ? ' needs' : 's need'} your call`
    : questions ? `${questions} question${questions === 1 ? '' : 's'} to answer` : counts.follow_ups ? `${counts.follow_ups} follow-up${counts.follow_ups === 1 ? '' : 's'} to write`
    : counts.inbox ? `${counts.inbox} new job${counts.inbox === 1 ? '' : 's'} to look through` : 'Nothing needs you right now'
  const way = calls ? [counts.ready ? TODAY_LINKS.ready_for_review : TODAY_LINKS.needs_you, 'Go through them']
    : questions ? ['/questions', 'Answer them'] : !counts.follow_ups && counts.inbox ? ['/applications', 'Go through them'] : null
  const setup = settingUp && <Checklist data={list} reload={loadList} owner={owner} runSearch={runSearch} flash={flash} />

  return (
    <>
      <header className="today-head">
        <div>
          <p className="hello">{hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'}. {now.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })}.</p>
          <h1>{headline}</h1>
          <p className="sub">
            {status?.llm && <span>Thinking with <Link className="link-btn" href="/settings?s=ai&open=providers">{status.llm.label || status.llm.provider}, {status.llm.model}</Link></span>}
            {status?.dry_run && <span className="chip mid">Practice mode, nothing is sent</span>}
          </p>
        </div>
        <div className="today-act">
          {way && <Link className="btn call" href={way[0]}>{way[1]}</Link>}
          {searching
            ? <button className="btn danger" disabled={!owner} title={owner ? '' : OWNER_ONLY} onClick={cancelSearch}><X className="ic" />Stop the search</button>
            : <button className="btn" disabled={!owner || running} title={owner ? 'Two titles in two places' : OWNER_ONLY} onClick={() => runSearch(true)}>Quick search</button>}
          <button className={`btn ${way ? '' : 'primary'}`} disabled={!owner || running || searching} title={owner ? '' : OWNER_ONLY} onClick={() => runSearch(false)}>
            {running || searching ? <span className="sp" /> : <Search className="ic" />}{running ? 'Starting' : searching ? 'Searching' : 'Run search'}</button>
        </div>
      </header>
      <Toast msg={msg} />
      {brandNew && setup}

      <nav className="tally" aria-label="Counts">
        <Count n={counts.ready} label="Ready to review" href={TODAY_LINKS.ready_for_review} tone="call" />
        <Count n={counts.needs_you} label="Needs you" href={TODAY_LINKS.needs_you} tone="call" />
        <Count n={questions} label="Questions" href="/questions" tone="call" hint="Questions only you can answer, across all your jobs" />
        <Count n={counts.interviews} label="Interviews in 48 h" href={TODAY_LINKS.interviews} tone="talk" />
        <Count n={counts.follow_ups} label="Follow-ups due" href={TODAY_LINKS.follow_ups} />
        <Count n={counts.inbox} label="New jobs" href="/applications" hint="New jobs in the Inbox" />
      </nav>

      <div className="cols">
        <div>
          <section className="sec">
            <h2>Your call</h2>
            <Waiting apps={apps} />
          </section>
          <section className="sec">
            <h2>Follow-ups due</h2>
            <FollowUps items={due} reload={() => { loadDue(); loadApps() }} flash={flash} />
          </section>
          {!brandNew && setup}
        </div>
        <div>
          <section className="sec">
            <h2>The agent</h2>
            <Queue owner={owner} flash={flash} />
          </section>
          <section className="sec">
            <h2>Job search</h2>
            <SearchSteps />
            {!owner && me && <div className="hint">{OWNER_ONLY}</div>}
          </section>
        </div>
      </div>
    </>
  )
}
