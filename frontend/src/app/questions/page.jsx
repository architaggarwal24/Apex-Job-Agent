// frontend/src/app/questions/page.jsx
//
// Questions for you: every question the agent needs from you, across all your jobs, answered once.
//
//   waiting   an application stopped on it; answering resumes every application whose questions
//             are then all answered
//   ahead     a queued job's form asks it (read ahead from Greenhouse) and nothing answers it yet;
//             answering saves it, so the agent won't stop there
//
// One item per question (same wording, same choices), listing the jobs that ask it. Answers are
// saved to the answer bank (Settings › Saved answers), where they can be changed later.
//   GET  /api/questions          POST /api/questions/answer {id, answer}
//   POST /api/questions/prefetch read the queued jobs' forms ahead
'use client'
import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { RefreshCw } from '@/components/icons'
import { api, send } from '@/lib/api'
import { useLiveEvents } from '@/lib/live'
import { OWNER_ONLY, useMe } from '@/lib/me'
import { SkeletonRows } from '@/components/layout/Skeleton'
import { isEnter } from '@/lib/keys'
import Toast from '@/components/ui/Toast'

const SENSITIVE = {
  demographic: 'A personal question. Only answer what you are comfortable sharing; "Prefer not to say" is fine where offered.',
  legal: 'A legal question. Answer it exactly as it applies to you.',
  declaration: 'A declaration. Read it before you agree.',
}

function Item({ item, owner, onDone, flash, first }) {
  const [value, setValue] = useState(item.suggested || '')
  const [busy, setBusy] = useState(false)
  const id = `q-${item.id.replace(/[^a-z0-9]/gi, '').slice(0, 40)}`
  const save = async () => {
    setBusy(true)
    try {
      const r = await send('/api/questions/answer', 'POST', { id: item.id, answer: value })
      const n = r.resumed?.length || 0
      flash(true, n ? `Saved. ${n} application${n === 1 ? '' : 's'} carrying on.` : 'Saved to your answers.')
      onDone()
    } catch (e) { flash(false, e.message) }
    setBusy(false)
  }
  const long = item.type === 'textarea'
  return (
    <li className={`qi ${item.waiting > 0 ? 't-call' : 't-new'}`} data-question={item.id}>
      <p className="qi-s"><i className="sq" aria-hidden="true" />{item.waiting > 0 ? `${item.waiting} application${item.waiting === 1 ? '' : 's'} waiting for this` : 'Asked by a job in the queue'}</p>
      <label className="qi-label" htmlFor={id}>{item.label}</label>
      {item.sensitive && <div className="hint">{SENSITIVE[item.sensitive]}</div>}
      <div className="qi-jobs m">
        Asked by {item.jobs.slice(0, 4).map((j, i) => (
          <span key={j.job_id}>{i ? ', ' : ''}<Link className="link-btn" href={`/applications?job=${encodeURIComponent(j.job_id)}`}>{j.company}</Link></span>))}
        {item.jobs.length > 4 && <span> and {item.jobs.length - 4} more</span>}
      </div>
      <div className="row qi-answer">
        {item.options?.length
          ? <select id={id} className="in grow" value={value} onChange={e => setValue(e.target.value)}>
              <option value="">Choose…</option>{item.options.map(o => <option key={o}>{o}</option>)}</select>
          : long
            ? <textarea id={id} className="in grow" rows={4} value={value} onChange={e => setValue(e.target.value)} />
            : <input id={id} className="in grow" value={value} onChange={e => setValue(e.target.value)}
                     onKeyDown={e => { if (isEnter(e) && value.trim() && owner && !busy) save() }} />}
        <button className={`btn ${first ? 'call' : 'primary'}`} disabled={!owner || busy || !value.trim()} title={owner ? '' : OWNER_ONLY} onClick={save}>
          {busy ? <span className="sp" /> : null}{item.waiting ? 'Answer and continue' : 'Save answer'}</button>
      </div>
    </li>
  )
}

export default function Questions() {
  const me = useMe()
  const owner = !!me?.owner
  const [data, setData] = useState(null)
  const [msg, setMsg] = useState(null)
  const flash = (ok, text) => setMsg({ ok, text })
  useEffect(() => { if (!msg) return undefined; const t = setTimeout(() => setMsg(null), 6000); return () => clearTimeout(t) }, [msg])
  const load = useCallback(() => api('/api/questions').then(setData).catch(() => setData({ items: [], unread: 0 })), [])
  useEffect(() => { load() }, [load])
  useEffect(() => {
    if (!data?.prefetching) return undefined
    const t = setTimeout(load, 2500)
    return () => clearTimeout(t)
  }, [data, load])
  useLiveEvents(load)

  const readAhead = async () => {
    try {
      const r = await send('/api/questions/prefetch', 'POST')
      flash(true, r.status === 'started' ? 'Reading the queued jobs’ forms…' : r.status === 'busy' ? 'Already reading them' : 'Every queued form that can be read ahead is up to date')
      load()
    } catch (e) { flash(false, e.message) }
  }

  const items = data?.items
  const waiting = items ? items.filter(i => i.waiting).length : 0
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Questions for you</h1>
          <p className="sub">Answer once and every job that asks gets the same answer. Your saved answers are in <Link className="link-btn" href="/settings?s=applying&open=answers">Settings</Link>.</p>
        </div>
        <div className="row">
          <button className="btn" disabled={!owner || data?.prefetching} title={owner ? 'Read the questions of queued Greenhouse jobs before the agent gets to them' : OWNER_ONLY} onClick={readAhead}>
            {data?.prefetching ? <span className="sp" /> : <RefreshCw className="ic" />}{data?.prefetching ? 'Reading the forms' : 'Read the queued forms'}</button>
        </div>
      </div>
      <Toast msg={msg} />
      {items === undefined && <SkeletonRows n={3} label="Loading your questions" />}
      {items && !items.length && (
        <div className="blank">
          <b>Nothing to answer.</b>
          <p>When an application stops on a question, or a queued job's form asks something your profile and saved answers don't cover, it shows up here.
            {data.unread > 0 && ` ${data.unread} queued form${data.unread === 1 ? '' : 's'} can still be read ahead.`}</p>
        </div>)}
      {items && items.length > 0 && (
        <>
          <p className="m qi-count">{items.length} question{items.length === 1 ? '' : 's'}{waiting ? `, ${waiting} holding up an application` : ''}.</p>
          <ul className="qi-list">{items.map((i, k) => <Item key={i.id} item={i} first={k === 0 && i.waiting > 0} owner={owner} onDone={load} flash={flash} />)}</ul>
        </>)}
    </>
  )
}
