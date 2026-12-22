// frontend/src/components/settings/SessionsTab.jsx
//
// Job-site logins.
//   For applying: the "Bring my logins" extension copies your everyday browser's job-site logins
//   into the Apex browser profile (runner/extension; the download is GET /api/settings/runner-extension.zip).
//   It pairs once with a code made here (POST /api/settings/browser/logins-code).
//   For searching with the Browser engine: the sessions saved for LinkedIn, Indeed and Naukri
//   (GET /api/settings/login-status), each can be cleared.
'use client'
import { useEffect, useState } from 'react'
import { api, send } from '@/lib/api'

const DOT = { logged_in: 'g', expired: 'y', not_logged_in: 'm', unknown: 'r' }

export default function SessionsTab() {
  const [logins, setLogins] = useState(null)
  const [err, setErr] = useState('')
  const load = () => api('/api/settings/login-status').then(setLogins).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])

  const clear = async platform => {
    if (!confirm(`Clear the saved ${platform} session? You'll need to log in again next run.`)) return
    try { await send(`/api/settings/clear-cookies/${platform}`, 'POST'); setErr(''); load() } catch (e) { setErr(e.message) }
  }

  const [code, setCode] = useState(null)
  const [codeErr, setCodeErr] = useState('')
  const makeCode = async () => {
    try { setCode(await send('/api/settings/browser/logins-code', 'POST')); setCodeErr('') } catch (e) { setCodeErr(e.message) }
  }

  return (
    <>
    <section className="auto-sec" data-section="bring-logins">
      <h3 className="bl-h">For applying: bring your logins</h3>
      <p className="m">The browser Apex opens has a profile of its own, so it starts logged out. This small browser
        extension copies your job sites' logins (LinkedIn, Naukri, Indeed, Workday, Greenhouse…, nothing else) from the
        browser you use every day into Apex's. They never leave this computer.</p>
      <ol className="bl-steps">
        <li><a className="btn sm" href="/api/settings/runner-extension.zip" download data-extension-download>Download the extension</a> and unzip it.</li>
        <li><b>Chrome, Edge, Opera, Brave, Dia, Comet:</b> open <code>chrome://extensions</code> (Edge: <code>edge://extensions</code>), turn on
          Developer mode, click <b>Load unpacked</b> and pick the unzipped folder. <b>Firefox:</b> <code>about:debugging</code>, then This Firefox,
          Load Temporary Add-on, and pick <code>manifest.json</code> (it stays until Firefox restarts).</li>
        <li>Click the extension's icon and enter this code (once per browser), then <b>Copy my logins to Apex</b>.
          Do it again whenever a site logs you out.{' '}
          <span className="row" style={{ display: 'inline-flex', gap: 'var(--sp2)', verticalAlign: 'middle' }}>
            {code
              ? <b className="mono bl-code" data-logins-code aria-label={`Pairing code ${code.code.split('').join(' ')}`}>{code.code.slice(0, 3)} {code.code.slice(3)}</b>
              : null}
            <button className="btn sm" onClick={makeCode}>{code ? 'New code' : 'Show a pairing code'}</button>
          </span>
          {code && <span className="m"> Valid for {code.valid_minutes} minutes, for one browser.</span>}
          {codeErr && <span className="msg-err"> {codeErr}</span>}</li>
      </ol>
    </section>
    <div className="auto-sec">
      <h3 className="bl-h">For searching with the Browser engine</h3>
      <p className="m" style={{ marginBottom: 16 }}>
        No passwords are stored anywhere: you log in once in the browser window Apex opens,
        and that session is kept (encrypted) from then on.
      </p>
      {['linkedin', 'indeed', 'naukri'].map(platform => {
        const s = logins?.[platform]
        return (
          <div key={platform} className="provider-row row" style={{ flexWrap: 'nowrap' }}>
            <span className={`dot ${DOT[s?.status] || 'm'}`} />
            <b style={{ flex: 1 }}>{{ linkedin: 'LinkedIn', indeed: 'Indeed', naukri: 'Naukri' }[platform]}</b>
            <span className="m" style={{ marginRight: 12 }}>{s?.message || '…'}</span>
            <button className="btn danger sm" onClick={() => clear(platform)}>Clear session</button>
          </div>
        )
      })}
      {err && <div className="msg-err" style={{ marginTop: 8 }}>{err}</div>}
    </div>
    </>
  )
}
