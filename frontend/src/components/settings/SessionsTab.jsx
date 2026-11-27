// frontend/src/components/settings/SessionsTab.jsx
//
// Job-site logins. On your computer: the "Bring my logins" extension copies your everyday
// browser's job-site logins into the runner's Apex browser (runner/extension, the download is
// GET /api/settings/runner-extension.zip). On this server: the sessions saved for LinkedIn,
// Indeed and Naukri (GET /api/settings/login-status), each can be cleared.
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

  return (
    <>
    <section className="card section" data-section="bring-logins">
      <h3 className="bl-h">On your computer: bring your logins</h3>
      <p className="m">The runner's browser has an Apex profile of its own, so it starts logged out. This small browser
        extension copies your job sites' logins (LinkedIn, Naukri, Indeed, Workday, Greenhouse…, nothing else) from the
        browser you use every day to the runner on the same computer. They never go to this server.</p>
      <ol className="bl-steps">
        <li><a className="btn sm" href="/api/settings/runner-extension.zip" download data-extension-download>Download the extension</a> and unzip it.</li>
        <li><b>Chrome, Edge, Opera, Brave, Dia, Comet:</b> open <code>chrome://extensions</code> (Edge: <code>edge://extensions</code>), turn on
          Developer mode, click <b>Load unpacked</b> and pick the unzipped folder. <b>Firefox:</b> <code>about:debugging</code> → This Firefox →
          Load Temporary Add-on → pick <code>manifest.json</code> (it stays until Firefox restarts).</li>
        <li>With the runner started, click the extension's icon, enter the 6-digit code the runner shows (once), then{' '}
          <b>Copy my logins to Apex</b>. Do it again whenever a site logs you out.</li>
      </ol>
    </section>
    <div className="card section">
      <h3 className="bl-h">On this server</h3>
      <p className="m" style={{ marginBottom: 16 }}>
        No passwords are stored anywhere — you log in once in the browser window the agent opens,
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
