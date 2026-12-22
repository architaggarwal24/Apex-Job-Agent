// frontend/src/components/applications/ReviewPanel.jsx
//
// Review one ready_for_review application (used by the Review queue and the side panel):
//   * every field from the review packet (GET /api/applications/{id}/review), flagged
//     first, with its source badge and confidence chip; edit one inline (POST .../review/edit)
//     with "Remember this answer" (auto) or not (once);
//   * the screenshots, as a carousel;
//   * the resume made for this job (components/resume/JobResume.jsx): what was reworded, what
//     the fact check took back, preview, use it or your standard resume;
//   * the kit: which resume goes with it (swap: PUT /api/kits/{id}/resume) and the cover
//     letter (rewrite: POST /api/kits/{id}/regenerate);
//   * Approve (POST .../review/approve), Skip (POST .../review/reject), or describe
//     corrections and submit (POST /api/apply/submit) - the old Apply page's "Correct & submit".
// With no packet (an application reviewed the older way) the session's screenshots are shown
// and Approve / Correct go through /api/apply/submit. An assist-mode application (the agent
// prepared it; you apply on the site) shows its assist pack instead - assist mode never submits.
//
// Only the flagged fields are listed at first (the rest came from your profile or your saved
// answers); "Show all N fields" lists every one. Nothing flagged: all fields are shown.
//
// Two sizes of the same thing: `stage` is the Review queue's big sheet (ring, title and facts
// at the top); without it, the side panel's narrow one, whose own header names the job.
// Both end in the key dock. Approving closes the ring, plays its two notes and lifts the
// sheet; the board says "Sent" only when the server does.
//
// Keys (when `keys`): A approve, E edit, S skip, N next, ? help.
'use client'
import { useCallback, useEffect, useRef, useState } from 'react'
import { motion } from 'motion/react'
import { api, send } from '@/lib/api'
import { copyText, useShortcuts } from '@/lib/live'
import { AssistPack } from './ApplyTab'
import { isEnter } from '@/lib/keys'
import JobResume from '@/components/resume/JobResume'
import FitRing from '@/components/ui/FitRing'
import Key from '@/components/ui/Key'
import Trail from './Trail'
import { ArrowRight, Edit, ExternalLink, Flag, Hourglass, Send, Skip } from '@/components/icons'
import { fitOf } from '@/lib/filters'
import { applyHost, sourceName } from '@/lib/stages'
import { play } from '@/lib/sound'
import { SkeletonCard } from '@/components/layout/Skeleton'

const SOURCE = { user: 'You', answer_bank: 'Saved answer', profile: 'Profile', ai: 'Written by AI' }
const FROM = [['profile', 'from your profile'], ['answer_bank', 'from saved answers'], ['user', 'typed by you'], ['ai', 'written by AI']]
const LIFT_MS = 950                    // the ring closes, the sheet lifts, then the next one
const shotName = p => String(p).split(/[\\/]/).pop()

function Carousel({ urls }) {
  const [i, setI] = useState(0)
  if (!urls.length) return <p className="m">No screenshot was saved.</p>
  const n = Math.min(i, urls.length - 1)
  return (
    <div className="shots">
      <a href={urls[n]} target="_blank" rel="noreferrer"><img src={urls[n]} alt={`Page ${n + 1} of the filled form`} /></a>
      {urls.length > 1 && <div className="row">
        <button className="btn sm" disabled={n === 0} onClick={() => setI(n - 1)} aria-label="Previous screenshot">‹</button>
        {urls.map((_, k) => <button key={k} className={`btn sm ${k === n ? 'primary' : ''}`} onClick={() => setI(k)}>Page {k + 1}</button>)}
        <button className="btn sm" disabled={n === urls.length - 1} onClick={() => setI(n + 1)} aria-label="Next screenshot">›</button>
      </div>}
    </div>
  )
}

function FieldRow({ f, editing, setEditing, onSave, onLook }) {
  const [val, setVal] = useState(f.value ?? '')
  const [remember, setRemember] = useState(true)
  const [busy, setBusy] = useState(false)
  const input = useRef(null)
  useEffect(() => { if (editing) { setVal(f.value ?? ''); setTimeout(() => input.current?.focus(), 0) } }, [editing])
  const save = async () => { setBusy(true); const ok = await onSave(f, val, remember); setBusy(false); if (ok) setEditing('') }
  return (
    <li className={`fld ${f.flagged ? 'flagged' : ''} ${editing ? 'editing' : ''}`} onPointerEnter={onLook} onFocus={onLook}>
      <div className="fld-l">{f.label}{f.required ? <span className="req" title="Required"> *</span> : ''}{f.flagged && <small><Flag weight="fill" className="ic" aria-hidden="true" />{f.reason}</small>}</div>
      <div className="fld-v">{editing ? (
        <div className="fld-e">
          {f.options?.length
            ? <select ref={input} className="in" aria-label={f.label} value={val} onChange={e => setVal(e.target.value)}><option value="">Choose…</option>{f.options.map(o => <option key={o}>{o}</option>)}</select>
            : f.type === 'textarea' || String(val).length > 80
              ? <textarea ref={input} className="in" aria-label={f.label} value={val} onChange={e => setVal(e.target.value)} />
              : <input ref={input} className="in" aria-label={f.label} value={val} onChange={e => setVal(e.target.value)} onKeyDown={e => { if (isEnter(e)) save(); if (e.key === 'Escape') { e.stopPropagation(); setEditing('') } }} />}
          <label className="chk"><input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)} /> Remember this answer</label>
          <div className="row"><button className="btn sm primary" disabled={busy} onClick={save}>{busy ? 'Saving' : 'Save'}</button><button className="btn sm" onClick={() => setEditing('')}>Cancel</button></div>
        </div>
      ) : <button type="button" className="rv-val" onClick={() => setEditing(f.id)} title="Change this">{String(f.value ?? '') || <span className="m">Empty</span>}</button>}</div>
      <div className={`fld-s src-${f.source}`} title="Where this came from, and how sure the agent is">{SOURCE[f.source] || f.source}{f.confidence < 0.995 && <small>{Math.round((f.confidence || 0) * 100)}% sure</small>}</div>
    </li>
  )
}

function Kit({ jobId, flash }) {
  const [kit, setKit] = useState(null)
  const [resumes, setResumes] = useState([])
  const [busy, setBusy] = useState('')
  const load = useCallback(() => {
    api(`/api/kits/${jobId}`).then(k => setKit(k.current)).catch(() => setKit(null))
    api('/api/resumes').then(r => setResumes(r.resumes || [])).catch(() => setResumes([]))
  }, [jobId])
  useEffect(() => { load() }, [load])
  const swap = async id => {
    setBusy('resume')
    try { await send(`/api/kits/${jobId}/resume`, 'PUT', { variant_id: Number(id) }); flash(true, 'Resume changed for this application'); load() } catch (e) { flash(false, e.message) }
    setBusy('')
  }
  const rewrite = async () => {
    setBusy('letter')
    try { await send(`/api/kits/${jobId}/regenerate`, 'POST', {}); flash(true, 'Cover letter rewritten'); load() } catch (e) { flash(false, e.message) }
    setBusy('')
  }
  return (
    <div className="pn-sec">
      <h3 className="pn-h">Resume file and cover letter</h3>
      <div className="row">
        <span className="m">Resume file:</span>
        {resumes.length ? (
          <select className="in" style={{ width: 'auto' }} value={kit?.variant_id ?? ''} disabled={busy === 'resume'} onChange={e => e.target.value && swap(e.target.value)} aria-label="Resume for this application">
            {kit?.variant_id == null && <option value="">{kit ? 'Default resume file' : 'Default resume'}</option>}
            {resumes.map(r => <option key={r.id} value={r.id}>{r.label}{r.is_default ? ' (default)' : ''}</option>)}
          </select>) : <span>{kit?.variant_label || 'resume.pdf'}</span>}
        {kit && resumes.length > 0 && <span className="m">{kit.selection === 'override' ? 'chosen by you - uploaded instead of a tailored copy' : kit.reason}</span>}
      </div>
      {kit?.summary && <><div className="m" style={{ marginTop: '.5rem' }}>Tailored summary</div><div className="pn-text">{kit.summary}</div></>}
      <div className="row" style={{ marginTop: '.5rem' }}><span className="m">Cover letter</span>
        {kit?.cover_letter && <button className="btn sm" onClick={() => copyText(kit.cover_letter)}>Copy</button>}
        <button className="btn sm" disabled={busy === 'letter'} onClick={rewrite}>{busy === 'letter' ? 'Writing…' : kit?.cover_letter ? 'Rewrite' : 'Write one'}</button></div>
      {kit?.cover_letter ? <pre className="pn-draft">{kit.cover_letter}</pre> : <div className="m">No cover letter in this application's kit.</div>}
    </div>
  )
}

export default function ReviewPanel({ app, onChanged, onNext, onOpen, flash, keys = false, stage = false }) {
  const jobId = app.job_id
  const [packet, setPacket] = useState(undefined)        // undefined loading, null none
  const [shots, setShots] = useState([])
  const [editing, setEditing] = useState('')
  const [help, setHelp] = useState(false)
  const [corr, setCorr] = useState('')
  const [busy, setBusy] = useState('')                    // '' | approve | skip | correct
  const [phase, setPhase] = useState('')                  // '' | done (the ring closes) | away (being submitted)
  const [look, setLook] = useState(-1)                    // the field under the pointer: its segment thickens
  const [detail, setDetail] = useState(null)
  const [assist, setAssist] = useState(false)
  const timer = useRef(null)
  useEffect(() => () => clearTimeout(timer.current), [])

  const load = useCallback(async () => {
    api(`/api/applications/${jobId}`).then(a => { setDetail(a); setAssist(!!(a.events || [])
      .findLast(e => e.kind === 'transition' && e.to_stage === 'ready_for_review')?.detail?.assist) }).catch(() => {})
    try { const p = await api(`/api/applications/${jobId}/review`); setPacket(p); setShots(p.screenshot_urls || []) }
    catch (e) {
      if (e.status !== 404) flash(false, e.message)
      setPacket(null)
      api(`/api/apply/status/${jobId}`).then(s => setShots((s.screenshots || []).map(p => `/screenshots/${shotName(p)}`))).catch(() => setShots([]))
    }
  }, [jobId])
  const [showAll, setShowAll] = useState(false)
  useEffect(() => { setPacket(undefined); setEditing(''); setCorr(''); setShowAll(false); load() }, [load])

  const fields = packet ? packet.fields.toSorted((a, b) => (b.flagged ? 1 : 0) - (a.flagged ? 1 : 0)) : []
  const flaggedCount = fields.filter(f => f.flagged).length
  const listed = showAll || !flaggedCount ? fields : fields.filter(f => f.flagged || f.id === editing)
  const saveField = async (f, value, remember) => {
    try {
      const r = await send(`/api/applications/${jobId}/review/edit`, 'POST', { field_id: f.id, value, remember: remember ? 'auto' : 'once' })
      flash(true, r.remembered ? `Saved and remembered (${r.remembered.scope})` : 'Saved for this application only')
      load(); return true
    } catch (e) { flash(false, e.message); return false }
  }
  // `sent`: an approval, which gets its moment before the next one comes up.
  const act = async (what, fn, ok, sent = false) => {
    setBusy(what)
    try {
      const r = await fn()
      flash(true, typeof ok === 'function' ? ok(r) : ok)
      if (sent) {
        play('sent'); setPhase('done')
        timer.current = setTimeout(() => { setPhase(r?.dry_run ? '' : 'away'); setBusy(''); onChanged(); onNext() }, LIFT_MS)
        return
      }
      onChanged(); onNext()
    } catch (e) { play('no'); flash(false, e.message) }
    setBusy('')
  }
  const approve = () => act('approve', () => (packet ? send(`/api/applications/${jobId}/review/approve`, 'POST') : send(`/api/apply/submit/${jobId}`, 'POST', { corrections: [] })),
    r => (r?.dry_run ? 'Approved. Practice mode is on, so the form is filled but not sent' : 'Approved, sending it now'), true)
  const skip = () => { if (confirm(`Skip ${app.title} at ${app.company}?`)) act('skip', () => send(`/api/applications/${jobId}/review/reject`, 'POST', { reason: 'Skipped in review' }), 'Skipped') }
  const correct = () => act('correct', () => send(`/api/apply/submit/${jobId}`, 'POST', { corrections: [corr.trim()] }), 'Sending with your corrections', true)
  const editFirst = () => { const f = fields.find(x => x.flagged) || fields[0]; if (f) setEditing(f.id) }

  useShortcuts({ a: () => { if (!busy && !phase) approve() }, e: editFirst, s: () => { if (!busy && !phase && packet) skip() }, n: onNext,
                 '?': () => setHelp(h => !h) }, keys && !editing && !assist)
  useShortcuts({ n: onNext }, keys && assist)

  if (packet === undefined) return <div className="rv-scroll"><div className="sheet"><SkeletonCard lines={8} label="Loading the review" /></div></div>
  const dock = (children) => <div className="dock glass" role="toolbar" aria-label="Decide">{children}</div>
  if (assist) return (
    <>
      <div className="rv-scroll"><div className="sheet">
        {stage && <div className="sh-head plain"><div><h2 className="sh-title">{app.title}</h2><p className="sh-co">{app.company}</p></div></div>}
        <p className="m">Assist mode: the agent prepared this one, and you apply on the site.</p>
        <AssistPack app={app} onChanged={() => { onChanged(); onNext() }} flash={flash} />
      </div></div>
      {dock(<Key k="N" match={['n']} live={keys} icon={ArrowRight} onClick={onNext} title="N">Next</Key>)}
    </>)

  const score = fitOf(app)
  const done = phase === 'done' || phase === 'away'
  const form = app.apply_url && app.apply_url !== app.url ? applyHost(app.apply_url) : ''
  const sources = FROM.map(([k, words]) => [fields.filter(f => f.source === k).length, words]).filter(([n]) => n)
  const ring = <FitRing size={stage ? 'lg' : 'md'} score={score} fields={fields} active={done ? -1 : look} done={done} quick={app.fit_kind === 'quick'}>
    {stage ? (fields.length ? `${score == null ? 'no score' : 'fit'}, ${fields.length} field${fields.length === 1 ? '' : 's'}` : 'fit') : ''}</FitRing>
  const call = done ? ['Approved, on its way', Send] : flaggedCount ? [`Your call, ${flaggedCount} to check`, Flag] : ['Your call, nothing to check', Hourglass]
  const Icon = call[1]
  const status = <p className={`note ${done ? 'ok' : ''}`} role="status"><Icon weight="fill" className="ic" aria-hidden="true" />{call[0]}</p>
  const from = sources.length > 0 && <p className="sh-from">{sources.map(([n, w], i) => <span key={w}>{i ? ', ' : ''}<b>{n}</b> {w}</span>)}</p>
  return (
    <>
      <div className="rv-scroll">
        <motion.div className={`sheet ${stage ? 'big' : ''}`} initial={stage ? { opacity: 0, y: 18 } : false}
          animate={phase === 'done' ? { opacity: 0, y: -40, transition: { delay: 0.62, duration: 0.26, ease: [0.7, 0, 0.84, 0] } } : { opacity: 1, y: 0 }}>
          {stage ? (
            <div className="sh-side">{ring}{detail && <Trail app={detail} fields={fields.length} />}</div>
          ) : <div className="sh-mini">{ring}<div>{status}{from}</div></div>}
          <div className="sh-body">
            {stage && <header className="sh-head"><div>
              {status}
              <h2 className="sh-title">{app.title}</h2>
              <p className="sh-co">{app.company}{app.location ? `, ${app.location}` : ''}{app.salary ? `, ${app.salary}` : ''}, applies on {form || sourceName(app.source)}</p>
              {from}</div>
              {onOpen && <button className="tool" onClick={onOpen} title="Open every detail of this job" aria-label="Open every detail of this job"><ExternalLink className="ic" /></button>}</header>}
            {help && <div className="help" role="dialog" aria-label="Keyboard shortcuts">
              <b>Keys</b> <kbd>A</kbd> approve, <kbd>E</kbd> change the first field to check, <kbd>S</kbd> skip, <kbd>N</kbd> next, <kbd>?</kbd> this help.
              <div className="m">They are ignored while you type.</div></div>}
            {packet ? (fields.length ? (
              <section onPointerLeave={() => setLook(-1)}>
                <ul className="flds" aria-label="Fields">
                  {listed.map(f => <FieldRow key={f.id} f={f} editing={editing === f.id} setEditing={setEditing} onSave={saveField} onLook={() => setLook(fields.indexOf(f))} />)}</ul>
                {flaggedCount > 0 && flaggedCount < fields.length && (
                  <button className="link-btn rv-more" onClick={() => setShowAll(v => !v)} aria-expanded={showAll} data-show-all>
                    {showAll ? `Show only the ${flaggedCount} to check` : `Show all ${fields.length} fields`}</button>)}
              </section>) : <p className="m">The form had no fields to review (a one-click apply).</p>)
              : <p className="m">There is no field list for this one. Check the screenshot, then approve it or write what to change.</p>}
            <section className="pn-sec"><h3 className="pn-h">The filled form</h3><Carousel urls={shots} /></section>
            <JobResume jobId={jobId} flash={flash} />
            <Kit jobId={jobId} flash={flash} />
            <section className="pn-sec">
              <h3 className="pn-h">Tell the agent what to change</h3>
              <textarea className="in" aria-label="Corrections in your own words" placeholder="Change experience to 2 years…" value={corr} onChange={e => setCorr(e.target.value)} />
              <div className="row" style={{ marginTop: '.5rem' }}><button className="btn" disabled={!!busy || done || !corr.trim()} onClick={correct}>{busy === 'correct' ? 'Sending' : 'Change it and send'}</button></div>
            </section>
          </div>
        </motion.div>
      </div>
      {dock(<>
        {packet && <Key k="S" match={['s']} live={keys && !editing} icon={Skip} state={busy === 'skip' ? 'busy' : ''} disabled={!!busy || done} onClick={skip}>Skip</Key>}
        <Key k="N" match={['n']} live={keys && !editing} icon={ArrowRight} onClick={onNext}>Next</Key>
        {packet && <Key k="E" match={['e']} live={keys && !editing} icon={Edit} disabled={!!busy || done || !fields.length} onClick={editFirst}>Change</Key>}
        <Key k="A" match={['a']} live={keys && !editing} icon={Send} tone="call" state={done ? 'done' : busy === 'approve' ? 'busy' : ''} disabled={!!busy || done} onClick={approve}>
          {done ? 'On its way' : busy === 'approve' ? 'Sending' : <>Approve<span className="long"> and send</span></>}</Key>
        <button className="tool dock-q" onClick={() => setHelp(h => !h)} aria-label="Keyboard shortcuts" aria-expanded={help} title="Keys (?)">?</button>
      </>)}
    </>
  )
}
