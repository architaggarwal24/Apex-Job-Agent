// frontend/src/components/settings/CloudSection.jsx
//
// Apex account & sync (/api/cloud/*, owner only): sign this computer in to your Apex
// account so the website's dashboard can show a summary of your job search. What is
// sent is listed right here, in the words of core/cloud.py, so nobody has to guess.
'use client'
import { useCallback, useEffect, useState } from 'react'
import { api, send } from '@/lib/api'
import { Msg, Section } from './AutomationParts'

const when = s => (s ? new Date(s).toLocaleString() : 'never')

export default function CloudSection({ owner }) {
  const [st, setSt] = useState(null)
  const [email, setEmail] = useState('')
  const [pw, setPw] = useState('')
  const [busy, setBusy] = useState('')
  const [m, setM] = useState(null)
  const load = useCallback(() => {
    if (!owner) return
    api('/api/cloud/status').then(setSt).catch(e => setM({ ok: false, text: e.message }))
  }, [owner])
  useEffect(() => { load() }, [load])

  const run = async (what, path, body, ok) => {
    setBusy(what); setM(null)
    try { const r = await send(path, 'POST', body); setSt(r); setM({ ok: true, text: ok(r) }); setPw('') }
    catch (e) { setM({ ok: false, text: e.message }) }
    setBusy('')
  }

  return (
    <Section id="cloud" title="Apex account & sync" owner={owner}
             hint="Optional. Sign in to your Apex account to see a summary of your job search on the website. Everything still runs here.">
      {!owner ? <div className="m">Only the owner account can connect this computer to an Apex account.</div>
        : st === null ? <div className="m">Loading…</div>
        : !st.configured ? (
          <div className="m">Sync is not set up on this computer. Add <code>APEX_CLOUD_URL</code> and <code>APEX_CLOUD_ANON_KEY</code> to
            your <code>.env</code> and restart Apex.</div>)
        : st.connected ? (<>
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 'var(--sp2)' }}>
            <div><b>Signed in as {st.email}</b><div className="m">Last sent: {when(st.last_sync)} · from {st.device}</div></div>
            <div className="row">
              <button className="btn primary" disabled={!!busy} onClick={() => run('sync', '/api/cloud/sync', undefined,
                r => `Sent ${r.sent.applications} applications and ${r.sent.profile_fields} profile fields`)}>
                {busy === 'sync' ? 'Sending…' : 'Sync now'}</button>
              <button className="btn" disabled={!!busy} onClick={() => run('out', '/api/cloud/disconnect', undefined, () => 'Signed out on this computer')}>
                Sign out</button>
            </div>
          </div>
          <Msg m={m} />
        </>) : (
          <form className="row auto-save" onSubmit={e => { e.preventDefault(); run('in', '/api/cloud/connect', { email, password: pw }, () => 'Signed in') }}>
            <input className="in" style={{ width: '16rem' }} type="email" autoComplete="email" placeholder="Email" aria-label="Apex account email"
                   value={email} onChange={e => setEmail(e.target.value)} />
            <input className="in" style={{ width: '12rem' }} type="password" autoComplete="current-password" placeholder="Password"
                   aria-label="Apex account password" value={pw} onChange={e => setPw(e.target.value)} />
            <button className="btn primary" type="submit" disabled={!!busy || !email || !pw}>{busy === 'in' ? 'Signing in…' : 'Sign in'}</button>
            <Msg m={m} />
          </form>)}
      {owner && st?.configured && (
        <details className="cloud-what" style={{ marginTop: 'var(--sp3)' }}>
          <summary className="m" style={{ cursor: 'pointer' }}>What is sent, and what never is</summary>
          <div className="grid2" style={{ marginTop: 'var(--sp2)' }}>
            <div><b>Sent when you sync</b>
              <ul className="pn-list m"><li>Profile summary: name, email, phone, profile links, city and country, current role, experience, and your highest degree</li>
                <li>Each application: title, company, place, source, stage, AI score and its dates</li>
                <li>This computer's name and Apex version</li></ul></div>
            <div><b>Never sent</b>
              <ul className="pn-list m"><li>API keys, passwords, job-site logins and cookies</li>
                <li>Resumes, screenshots, cover letters, notes and form answers</li>
                <li>Date of birth, gender, nationality, salary, notice period, marks and scores</li>
                <li>Work authorization, sponsorship, veteran, disability and ethnicity answers</li></ul></div>
          </div>
        </details>)}
    </Section>
  )
}
