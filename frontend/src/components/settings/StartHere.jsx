// frontend/src/components/settings/StartHere.jsx
//
// Settings › Start here: the four things that matter, in order, each with whether it is
// done (GET /api/setup/checklist), what is set now, and one button to the place to set it.
// Search titles and locations can be set right here (POST /api/search-prefs).
'use client'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { api, send } from '@/lib/api'
import { SETTINGS_PAGES } from '@/lib/settingsNav'
import { SkeletonCard } from '@/components/layout/Skeleton'
import Steps from '@/components/ui/Steps'
import { ChevronRight } from '@/components/icons'

const split = s => s.split(',').map(x => x.trim()).filter(Boolean)

export default function StartHere({ settings, owner, go }) {
  const [list, setList] = useState(null)
  const [status, setStatus] = useState(null)
  const [titles, setTitles] = useState('')
  const [places, setPlaces] = useState('')
  const [msg, setMsg] = useState(null)
  const load = () => api('/api/setup/checklist').then(l => {
    setList(l)
    const sp = l.items.find(i => i.key === 'search_prefs')
    setTitles((sp?.titles || []).join(', ')); setPlaces((sp?.locations || []).join(', '))
  }).catch(() => {})
  useEffect(() => { load(); api('/api/status').then(setStatus).catch(() => {}) }, [])
  if (!list || !settings) return <SkeletonCard lines={6} label="Loading the setup steps" />
  const item = k => list.items.find(i => i.key === k) || {}
  const savePrefs = async () => {
    try { await send('/api/search-prefs', 'POST', { positions: split(titles), locations: split(places) }); setMsg({ ok: true, text: 'Saved' }); load() }
    catch (e) { setMsg({ ok: false, text: e.message }) }
  }
  const mode = settings.apply_mode === 'assist' ? 'You apply on each site yourself; the agent prepares the answers.' : 'The agent fills each form; you check it and press Submit.'
  const steps = [
    { key: 'llm', done: item('llm').done, title: 'Choose the AI model',
      note: status?.llm ? `Using ${status.llm.label || status.llm.provider}, ${status.llm.model}. ${item('llm').done ? 'Tested and working.' : 'Not tested yet: press Test on its card.'}` : 'No provider yet.',
      body: <button className="btn primary" onClick={() => go('ai', 'providers')}>Open AI providers</button> },
    { key: 'you', done: item('resume').done && item('profile').done, title: 'Add your resume and details',
      note: `${item('resume').done ? 'Resume on file' : 'No resume yet'}, ${item('profile').done ? 'details complete' : `details ${(item('profile').detail || 'missing').replace(/_/g, ' ')}`}`,
      body: <Link className="btn primary" href="/profile">Open Profile</Link> },
    { key: 'search', done: item('search_prefs').done, title: 'Say what to search for', note: titles && places ? `${titles} in ${places}` : 'Job titles and places, separated by commas. Remote is always searched too.',
      body: <div className="sh-prefs">
        <input className="in" value={titles} onChange={e => { setTitles(e.target.value); setMsg(null) }} placeholder="AI Engineer, Backend Engineer" aria-label="Job titles" />
        <input className="in" value={places} onChange={e => { setPlaces(e.target.value); setMsg(null) }} placeholder="Bengaluru, Pune" aria-label="Places" />
        <button className="btn primary" disabled={!split(titles).length || !split(places).length} onClick={savePrefs}>Save</button>
        {msg && <span className={msg.ok ? 'msg-ok' : 'msg-err'}>{msg.text}</span>}</div> },
    { key: 'who', done: true, title: 'Decide who sends applications', note: `${mode} It fills forms in a browser on this computer.`,
      body: <div className="row"><button className="btn" onClick={() => go('applying', 'modes')}>Change who submits</button>
        <button className="btn" onClick={() => go('applying', 'runner')}>Choose the browser</button>
        {!owner && <span className="m">Only the owner account can change these.</span>}</div> },
  ]
  return (
    <div className="start-here">
      <Steps label="Setup" steps={steps} />
      <h3 className="sh-h">Everything else is optional</h3>
      <div className="sh-more">
        {SETTINGS_PAGES.filter(([k]) => k !== 'start').map(([k, l, d]) => (
          <button key={k} className="sh-link" onClick={() => go(k)}><b>{l}</b><span>{d}</span><ChevronRight className="ic" aria-hidden="true" /></button>))}
      </div>
    </div>
  )
}
