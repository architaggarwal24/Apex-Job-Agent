// frontend/src/components/settings/RunnerSetupSection.jsx
//
// Settings › Applying › Where it runs › Set up this computer: download ApexRunner.exe (from
// the link saved in runner_download_url - a GitHub release built by
// .github/workflows/runner-exe.yml), make a sign-in file for this computer
// (POST /api/settings/runner-tokens/setup-file: a NEW token inside apex-runner.json), put both
// in one folder and double-click the exe. Owner only.
'use client'
import { useState } from 'react'
import { send } from '@/lib/api'
import { Msg, Section } from './AutomationParts'
import { useSettingsForm } from './AutomationTab'

export default function RunnerSetupSection({ settings, reload, owner }) {
  const f = useSettingsForm(settings, ['runner_download_url'], reload)
  const [label, setLabel] = useState('')
  const [m, setM] = useState(null)
  const url = settings?.runner_download_url || ''
  const makeFile = async () => {
    setM(null)
    try {
      const r = await fetch('/api/settings/runner-tokens/setup-file', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin',
        body: JSON.stringify({ label: label || 'My computer', server: window.location.origin }) })
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `HTTP ${r.status}`)
      const blob = await r.blob()
      const a = document.createElement('a')
      a.href = URL.createObjectURL(blob); a.download = 'apex-runner.json'; a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 5000)
      setM({ ok: true, text: 'Downloaded apex-runner.json - it holds a new runner token, shown nowhere else' }); setLabel('')
    } catch (e) { setM({ ok: false, text: e.message }) }
  }
  return (
    <Section id="runner-setup" title="Set up this computer" owner={owner}
             hint="Three steps, once per computer. After that, double-clicking ApexRunner is all it takes.">
      <ol className="bl-steps">
        <li><b>Get ApexRunner.exe</b> (Windows).{' '}
          {url ? <a className="btn sm" href={url} data-runner-download>Download ApexRunner.exe</a>
            : <span className="m">No download link saved yet: push the project to GitHub and tag a release (e.g. <code>v1.0.0</code>) -
              the included workflow builds the exe - then paste its link below.</span>}
          <div className="row" style={{ marginTop: '.5rem' }}>
            <input className="in" style={{ maxWidth: '34rem' }} aria-label="Download link for ApexRunner.exe" value={f.v.runner_download_url}
                   placeholder="https://github.com/you/apex/releases/latest/download/ApexRunner.exe"
                   onChange={e => f.set('runner_download_url', e.target.value)} spellCheck={false} />
            <button className="btn sm" disabled={!f.dirty.length} onClick={() => f.save()}>Save link</button><Msg m={f.m} />
          </div></li>
        <li><b>Make its sign-in file</b> - one per computer.
          <div className="row" style={{ marginTop: '.5rem' }}>
            <input className="in" style={{ maxWidth: '16rem' }} aria-label="Computer name" placeholder="Computer name, e.g. My laptop"
                   value={label} onChange={e => setLabel(e.target.value)} />
            <button className="btn sm primary" onClick={makeFile} data-setup-file>Download sign-in file</button><Msg m={m} />
          </div></li>
        <li><b>Put both in one folder and double-click ApexRunner.exe.</b> Windows may say it is from an unknown publisher:
          click <i>More info</i> → <i>Run anyway</i>. It shows a pairing code for the Bring-my-logins extension and keeps the
          sign-in, so the downloaded file can be deleted. Mac or Linux: <code>python runner/app.py</code> from a copy of the
          project, with the sign-in file next to it.</li>
      </ol>
    </Section>
  )
}
