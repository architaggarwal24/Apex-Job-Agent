// frontend/src/components/resume/JobResume.jsx
//
// Review › "Resume for this job": the copy of your resume made for this application.
//   * which file the application uploads (the tailored copy, a resume file you chose, or your file);
//   * every line that reads differently from your resume, next to your original;
//   * what the fact check took back, and why (a number or a tool your resume does not have,
//     a job that is not yours, a skill you do not list);
//   * preview it, download the PDF, tailor it again, or use your standard resume for this job.
//   GET /api/resume/jobs/{id}   POST .../tailor   PUT .../use {use}   POST /api/resume/preview {job_id}
'use client'
import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import { api, send } from '@/lib/api'
import { OWNER_ONLY } from '@/lib/me'
import { download } from '@/lib/resume'
import Preview from './Preview'

const KIND = { reverted: 'Put back to your wording', removed: 'Left out', restored: 'Put back' }

export default function JobResume({ jobId, flash, owner = true }) {
  const [v, setV] = useState(undefined)
  const [html, setHtml] = useState('')
  const [busy, setBusy] = useState('')
  const load = useCallback(() => api(`/api/resume/jobs/${jobId}`).then(setV).catch(() => setV(null)), [jobId])
  useEffect(() => { setHtml(''); load() }, [load])

  const act = async (what, fn, ok) => {
    setBusy(what)
    try { await fn(); flash(true, ok); setHtml(''); await load() } catch (e) { flash(false, e.message) }
    setBusy('')
  }
  const preview = async () => {
    if (html) { setHtml(''); return }
    try { setHtml((await send('/api/resume/preview', 'POST', { job_id: jobId })).html) } catch (e) { flash(false, e.message) }
  }

  if (v === undefined) return null
  if (v === null) return null
  const t = v.tailored
  const r = t?.report || {}
  const taken = r.items || []
  const head = <h3 className="pn-h">Resume for this job</h3>
  if (!v.has_base) return (
    <div className="pn-sec rs-job">{head}
      <div className="m">Build your resume on the <Link className="link-btn" href="/resume">Resume page</Link> and every application gets a copy tailored for its job, fact-checked against what you wrote.</div>
    </div>)
  if (!t) return (
    <div className="pn-sec rs-job">{head}
      <div className="row"><span className="m">{v.settings.tailor_resume ? 'Not tailored yet.' : 'Tailoring is off (Resume page).'} Uploading {v.uses.label}.</span>
        {v.settings.tailor_resume && <button className="btn sm" disabled={!owner || !!busy} title={owner ? '' : OWNER_ONLY}
          onClick={() => act('tailor', () => send(`/api/resume/jobs/${jobId}/tailor`, 'POST'), 'Tailored for this job')}>
          {busy === 'tailor' ? 'Tailoring…' : 'Tailor it now'}</button>}</div>
    </div>)

  const using = v.uses.kind === 'tailored'
  return (
    <div className="pn-sec rs-job">{head}
      <div className="row">
        <span className={`badge ${using ? 'b-fill' : 'b-idle'}`}>{using ? 'Uploading the tailored copy' : `Uploading ${v.uses.label}`}</span>
        {t.status === 'failed' && <span className="m">Tailoring did not work ({r.error || 'unknown'}).</span>}
        {t.status === 'ready' && v.uses.kind === 'override' && <span className="m">You chose a resume file for this job; it wins over the tailored copy.</span>}
        {r.edited_by_you && <span className="m">Edited by you.</span>}
      </div>
      {t.status !== 'failed' && <div className="m" style={{ marginTop: '.375rem' }}>
        {r.reworded || 0} line{r.reworded === 1 ? '' : 's'} reworded{r.summary_changed ? ', summary rewritten' : ''}.
        {' '}The fact check kept every employer, title, date and degree as yours{(r.reverted || r.removed) ? ` and took back ${(r.reverted || 0) + (r.removed || 0)} claim${(r.reverted || 0) + (r.removed || 0) === 1 ? '' : 's'} your resume does not make` : ''}.</div>}
      <div className="row" style={{ marginTop: '.5rem' }}>
        <button className="btn sm" onClick={preview}>{html ? 'Hide preview' : 'Preview'}</button>
        {t.has_pdf && using && <button className="btn sm" disabled={!!busy} onClick={() => download('/api/resume/export', { job_id: jobId, format: 'pdf' }).catch(e => flash(false, e.message))}>Download PDF</button>}
        <button className="btn sm" disabled={!owner || !!busy} title={owner ? '' : OWNER_ONLY}
          onClick={() => act('tailor', () => send(`/api/resume/jobs/${jobId}/tailor`, 'POST'), 'Tailored again')}>{busy === 'tailor' ? 'Tailoring…' : 'Tailor again'}</button>
        {t.status === 'ready' && <button className="btn sm" disabled={!owner || !!busy} title={owner ? '' : OWNER_ONLY}
          onClick={() => act('use', () => send(`/api/resume/jobs/${jobId}/use`, 'PUT', { use: 'standard' }), 'This job gets your standard resume')}>Use my standard resume</button>}
        {t.status === 'off' && <button className="btn sm" disabled={!owner || !!busy} title={owner ? '' : OWNER_ONLY}
          onClick={() => act('use', () => send(`/api/resume/jobs/${jobId}/use`, 'PUT', { use: 'tailored' }), 'This job gets the tailored copy')}>{busy === 'use' ? 'Printing…' : 'Use the tailored copy'}</button>}
      </div>
      {html && <Preview html={html} label="The tailored resume" />}
      {!!v.changes.length && <div className="rs-changes">
        {v.changes.map((c, i) => (
          <div className="rs-change" key={i}>
            <span className="m">{c.section}</span>
            <span className="rs-before">{c.original}</span>
            <span className="rs-after">{c.text}</span>
          </div>))}
      </div>}
      {!!taken.length && <details className="rs-taken">
        <summary>What the fact check changed ({taken.length})</summary>
        <ul>{taken.map((i, k) => (
          <li key={k}><b>{KIND[i.kind] || i.kind}</b> <span className="m">in {i.section}</span><br />
            “{i.text}”<span className="m"> - {i.why}</span></li>))}</ul>
      </details>}
    </div>
  )
}
