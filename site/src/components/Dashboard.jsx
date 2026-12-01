// The account dashboard: what your computers have synced (a summary of your job search),
// the download, and everything about the account itself - including deleting it.
'use client'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { Download, LogOut } from 'lucide-react'
import { configured, supabase } from '@/lib/supabase'
import { useSession } from '@/lib/useSession'
import { SITE } from '@/lib/site'
import { useDelayed } from '@/lib/useDelayed'
import NotConfigured from './NotConfigured'

const STAGE = {
  found: ['Found', ''], queued: ['Queued', ''], preparing: ['Preparing', ''], needs_you: ['Needs you', 'wait'],
  ready_for_review: ['Ready to review', 'wait'], submitted: ['Applied', 'good'], recruiter_screen: ['Recruiter screen', 'good'],
  technical_round: ['Technical round', 'good'], hiring_manager: ['Hiring manager', 'good'], offer: ['Offer', 'good'],
  rejected: ['Rejected', 'bad'], withdrawn: ['Withdrawn', ''], skipped: ['Skipped', ''], failed: ['Failed', 'bad'],
}
const ACTIVE = ['submitted', 'recruiter_screen', 'technical_round', 'hiring_manager', 'offer']
const INTERVIEW = ['recruiter_screen', 'technical_round', 'hiring_manager']
const date = s => (s ? new Date(s).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : '')
const ago = s => {
  if (!s) return 'never'
  const m = Math.round((Date.now() - new Date(s).getTime()) / 60000)
  return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`
}

export default function Dashboard() {
  const router = useRouter()
  const session = useSession()
  const [data, setData] = useState(null)
  const [err, setErr] = useState('')
  const [filter, setFilter] = useState('active')
  const [out, setOut] = useState(false)

  useEffect(() => { if (session === null && configured) router.replace('/signin/') }, [session, router])

  const load = useCallback(async () => {
    const [profile, devices, apps, synced] = await Promise.all([
      supabase.from('profiles').select('display_name, created_at').maybeSingle(),
      supabase.from('devices').select('id, name, app_version, last_seen_at').order('last_seen_at', { ascending: false }),
      supabase.from('synced_applications').select('job_key, title, company, location, source, stage, ai_score, applied_at, stage_entered_at, found_at')
        .order('stage_entered_at', { ascending: false, nullsFirst: false }).limit(1000),
      supabase.from('synced_profiles').select('data, updated_at').maybeSingle(),
    ])
    const bad = [profile, devices, apps, synced].find(r => r.error)
    if (bad) { setErr(bad.error.message); return }
    setData({ profile: profile.data, devices: devices.data || [], apps: apps.data || [], synced: synced.data })
  }, [])
  useEffect(() => { if (session) load() }, [session, load])
  // stale-while-revalidate: keep what is on screen, refetch when the tab comes back or the network returns
  useEffect(() => {
    if (!session) return undefined
    let last = Date.now()
    const again = () => { if (document.visibilityState === 'visible' && Date.now() - last > 15000) { last = Date.now(); load() } }
    window.addEventListener('focus', again); window.addEventListener('online', again); document.addEventListener('visibilitychange', again)
    return () => { window.removeEventListener('focus', again); window.removeEventListener('online', again); document.removeEventListener('visibilitychange', again) }
  }, [session, load])

  // removing synced data waits 8 s behind an Undo; until then it is only hidden here
  const [clearing, setClearing] = useState(null)
  const timer = useRef(null)
  const startClear = () => {
    setClearing({ msg: 'Synced data removed.' })
    timer.current = setTimeout(async () => {
      timer.current = null
      const { error } = await supabase.rpc('clear_my_synced_data')
      setClearing(null)
      if (error) setErr(error.message); else load()
    }, 8000)
  }
  const undoClear = () => { clearTimeout(timer.current); timer.current = null; setClearing(null) }
  useEffect(() => () => clearTimeout(timer.current), [])
  const view = clearing && data ? { ...data, apps: [], synced: null } : data
  const slow = useDelayed(!data && !err, 300)

  const counts = useMemo(() => {
    const a = view?.apps || []
    const n = st => a.filter(x => st.includes(x.stage)).length
    return [['Tracked', a.length], ['Applied', n(ACTIVE)], ['Interviews', n(INTERVIEW)], ['Offers', n(['offer'])], ['Needs you', n(['needs_you', 'ready_for_review'])]]
  }, [view])
  const rows = useMemo(() => {
    const a = view?.apps || []
    if (filter === 'active') return a.filter(x => ACTIVE.includes(x.stage) || ['needs_you', 'ready_for_review'].includes(x.stage))
    return a
  }, [view, filter])

  if (!configured) return <div className="wrap"><NotConfigured /></div>
  if (!session) return <div className="wrap"><p className="mut">Loading your account…</p></div>

  const user = session.user
  const name = data?.profile?.display_name || user.user_metadata?.display_name || user.email
  const signOut = async () => { setOut(true); await supabase.auth.signOut(); router.replace('/') }

  return (
    <div className="wrap">
      <div className="dash-head">
        <div><h1>{name}</h1><p className="mut" style={{ marginTop: '.25rem' }}>{user.email}</p></div>
        <div className="row">
          {SITE.download && <a className="btn primary sm" href={SITE.download}><Download aria-hidden="true" />Download Apex</a>}
          <button className="btn sm" onClick={signOut} disabled={out}><LogOut aria-hidden="true" />{out ? 'Signing out…' : 'Sign out'}</button>
        </div>
      </div>
      {err && <p className="err" role="alert" style={{ marginTop: '1rem' }}>Could not load your data: {err}</p>}

      <div className="counts" aria-label="Your job search in numbers">
        {counts.map(([l, n]) => <div key={l}><small>{l}</small><b>{data ? n : slow ? <span className="skel" style={{ width: '2ch' }}>00</span> : ' '}</b></div>)}
      </div>

      <div className="dgrid">
        <div>
          <section className="box" aria-labelledby="apps-h">
            <h2 id="apps-h">Applications
              <span className="row">
                <button className={`btn sm ${filter === 'active' ? '' : 'ghost'}`} onClick={() => setFilter('active')}>In play</button>
                <button className={`btn sm ${filter === 'all' ? '' : 'ghost'}`} onClick={() => setFilter('all')}>All</button>
              </span></h2>
            {!view ? (slow ? <SkelRows /> : null) : view.apps.length === 0 ? (
              <div className="empty">Nothing synced yet. To see your search here:
                <ol><li>Open Apex on your computer.</li><li>Go to Settings › You &amp; alerts › Apex account &amp; sync.</li>
                  <li>Sign in with this account and press Sync now.</li></ol></div>
            ) : rows.length === 0 ? <p className="empty">No applications in play right now. Switch to All to see everything.</p> : (
              <div style={{ overflowX: 'auto' }}>
                <table>
                  <thead><tr><th>Role</th><th>Stage</th><th className="mono">Fit</th><th>Since</th></tr></thead>
                  <tbody>{rows.slice(0, 200).map(a => {
                    const [label, tone] = STAGE[a.stage] || [a.stage, '']
                    return (
                      <tr key={a.job_key}>
                        <td><b>{a.title}</b><div className="mut">{[a.company, a.location].filter(Boolean).join(', ')}</div></td>
                        <td><span className={`stage-pill ${tone}`}>{label}</span></td>
                        <td className="mono">{a.ai_score ?? '–'}</td>
                        <td className="mut">{date(a.stage_entered_at || a.found_at)}</td>
                      </tr>)
                  })}</tbody>
                </table>
              </div>)}
          </section>
        </div>

        <div>
          <section className="box" aria-labelledby="dev-h">
            <h2 id="dev-h">Computers</h2>
            {!data ? (slow ? <p className="empty"><span className="skel" style={{ width: '60%' }}>.</span></p> : null) : data.devices.length === 0
              ? <p className="empty">No computer has synced yet.</p>
              : <dl className="kv">{data.devices.map(d => (
                <div key={d.id} style={{ display: 'contents' }}><dt>{d.name}</dt><dd>Version {d.app_version || 'unknown'}, synced {ago(d.last_seen_at)}</dd></div>))}</dl>}
          </section>

          <section className="box" aria-labelledby="prof-h">
            <h2 id="prof-h">Profile summary <small>{view?.synced ? `from ${ago(view.synced.updated_at)}` : ''}</small></h2>
            {view?.synced ? (
              <dl className="kv">{['full_name', 'email', 'phone', 'current_role', 'experience_years', 'location_city']
                .filter(k => view.synced.data?.[k]).map(k => (
                  <div key={k} style={{ display: 'contents' }}><dt>{k.replace(/_/g, ' ')}</dt><dd>{String(view.synced.data[k])}</dd></div>))}</dl>
            ) : <p className="empty">Synced from Apex on your computer. Identity answers are never synced.</p>}
          </section>

          <Account user={user} onClear={startClear} clearing={!!clearing} />
        </div>
      </div>
      {clearing && (
        <div className="toast" role="status">
          <span>{clearing.msg}</span>
          <button className="btn sm" onClick={undoClear}>Undo</button>
        </div>)}
    </div>
  )
}

// The table's shape while it loads, so nothing jumps when the rows arrive.
function SkelRows() {
  return (
    <table aria-hidden="true">
      <thead><tr><th>Role</th><th>Stage</th><th>Fit</th><th>Since</th></tr></thead>
      <tbody>{[62, 48, 70, 54].map(w => (
        <tr key={w}><td><span className="skel" style={{ width: `${w}%` }}>.</span><span className="skel" style={{ width: `${w - 20}%`, marginTop: 6 }}>.</span></td>
          <td><span className="skel" style={{ width: '5rem' }}>.</span></td><td><span className="skel" style={{ width: '2ch' }}>.</span></td>
          <td><span className="skel" style={{ width: '3rem' }}>.</span></td></tr>))}</tbody>
    </table>)
}

function Account({ user, onClear, clearing }) {
  const router = useRouter()
  const [confirmText, setConfirmText] = useState('')
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const del = async () => {
    if (busy) return
    setBusy(true)
    const { error } = await supabase.rpc('delete_my_account')
    if (error) { setBusy(false); return setMsg({ err: error.message }) }
    await supabase.auth.signOut(); router.replace('/')
  }
  return (
    <section className="box" aria-labelledby="acct-h">
      <h2 id="acct-h">Account</h2>
      <dl className="kv"><dt>Email</dt><dd>{user.email}</dd><dt>Since</dt><dd>{new Date(user.created_at).toLocaleDateString()}</dd></dl>
      <div className="row" style={{ marginTop: '1rem' }}>
        <Link className="btn sm" href="/forgot/">Change password</Link>
        <button className="btn sm" onClick={onClear} disabled={clearing}>Remove synced data</button>
      </div>
      <details style={{ marginTop: '1.25rem' }}>
        <summary className="mut" style={{ cursor: 'pointer', fontSize: '.875rem' }}>Delete account</summary>
        <p className="mut" style={{ fontSize: '.875rem', margin: '.75rem 0' }}>This deletes your account and everything synced to it, now and for good.
          Apex on your computer keeps working without an account. Type <b>delete</b> to confirm.</p>
        <div className="row"><input className="in" style={{ maxWidth: '10rem' }} value={confirmText} onChange={e => setConfirmText(e.target.value)} aria-label="Type delete to confirm" />
          <button className="btn sm danger" disabled={busy || confirmText.trim().toLowerCase() !== 'delete'} onClick={del}>{busy ? 'Deleting…' : 'Delete my account'}</button></div>
      </details>
      {msg?.err && <p className="err" role="alert" style={{ marginTop: '.75rem' }}>{msg.err}</p>}
      {msg?.ok && <p className="ok" role="status" style={{ marginTop: '.75rem' }}>{msg.ok}</p>}
    </section>
  )
}
