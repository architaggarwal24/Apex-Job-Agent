// frontend/src/components/settings/BackupsSection.jsx
//
// Backups (core/backup.py, owner only): one a day while Apex is open, and Back up now.
// Each is one .zip of every database, your resume files and saved logins (encrypted as they are
// stored). The encryption key is not in it - on purpose - so this says where the key is and to
// keep a copy of it somewhere else.
//   GET /api/backups   POST /api/backups   GET /api/backups/{name}   POST /api/settings {auto_backup}
'use client'
import { useCallback, useEffect, useState } from 'react'
import { Download } from '@/components/icons'
import { api, send } from '@/lib/api'
import { Msg, Section, Toggle } from './AutomationParts'

const size = n => (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`)
const when = iso => { try { return new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) } catch { return iso } }

export default function BackupsSection({ owner }) {
  const [st, setSt] = useState(null)
  const [busy, setBusy] = useState(false)
  const [m, setM] = useState(null)
  const load = useCallback(() => { if (owner) api('/api/backups').then(setSt).catch(e => setM({ ok: false, text: e.message })) }, [owner])
  useEffect(() => { load() }, [load])

  const now = async () => {
    setBusy(true); setM(null)
    try { const r = await send('/api/backups', 'POST'); setM({ ok: true, text: `Backed up (${size(r.size)})` }); load() }
    catch (e) { setM({ ok: false, text: e.message }) }
    setBusy(false)
  }
  const toggle = async on => {
    try { await send('/api/settings', 'POST', { auto_backup: on ? 'true' : 'false' }); load() } catch (e) { setM({ ok: false, text: e.message }) }
  }

  return (
    <Section id="backups" title="Backups" owner={owner}
             hint="Everything Apex keeps about your search - jobs, applications, profile, resumes, answers, settings - in one file.">
      {!owner ? <div className="m">Only the owner account can make and download backups.</div>
        : st === null ? <div className="m">Loading…</div> : (<>
          <Toggle label="Back up every day while Apex is open" hint={`The newest ${st.keep} are kept, in ${st.folder}`}
                  checked={st.auto} onChange={toggle} name="auto_backup" />
          <div className="alert" style={{ margin: 'var(--sp2) 0' }}>
            <div><b>Keep a copy of your encryption key somewhere else.</b> Your API keys, saved logins and resume files inside a backup can only be
              read with it, and it is not in the backup (a backup carrying its own key would protect nothing).
              {st.key.where === 'file' ? <> It is the file <code>{st.key.path}</code>.</> : <> It is set in <code>APP_ENCRYPTION_KEY</code>.</>}</div>
          </div>
          <div className="row">
            <button className="btn primary" disabled={busy} onClick={now}>{busy ? <span className="sp" /> : null}{busy ? 'Backing up…' : 'Back up now'}</button>
            <Msg m={m} />
          </div>
          {st.backups.length ? (
            <ul className="rs-versions" style={{ marginTop: 'var(--sp2)' }}>{st.backups.map(b => (
              <li key={b.name} className="row"><span>{when(b.created)}</span><span className="m">{size(b.size)}</span><span className="spacer" />
                <a className="btn sm" href={`/api/backups/${encodeURIComponent(b.name)}`} download><Download className="ic" />Download</a></li>))}</ul>
          ) : <p className="m" style={{ marginTop: 'var(--sp2)' }}>No backup yet.</p>}
          <p className="hint">To restore one: quit Apex, unzip it into the Apex data folder (the folder that holds <code>data</code>), put your key back, start Apex.</p>
        </>)}
    </Section>
  )
}
