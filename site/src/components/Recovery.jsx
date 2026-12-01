// Forgot password (send the link) and reset (set a new one after following it).
'use client'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { configured, supabase } from '@/lib/supabase'
import NotConfigured from './NotConfigured'

export function Forgot() {
  const [email, setEmail] = useState('')
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const send = async e => {
    e.preventDefault()
    if (busy) return
    if (!email) return setMsg({ err: 'Enter the email you signed up with.' })
    setBusy(true)
    const { error } = await supabase.auth.resetPasswordForEmail(email, { redirectTo: `${window.location.origin}/reset/` })
    setBusy(false)
    setMsg(error ? { err: error.message } : { ok: `If ${email} has an account, a reset link is on its way.` })
  }
  return (
    <div className="auth">
      <h1>Reset your password</h1>
      <p className="sub">We will email you a link to choose a new one.</p>
      {!configured ? <NotConfigured /> : <form onSubmit={send} noValidate>
        <div className="fg"><label htmlFor="email">Email</label>
          <input id="email" className="in" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} /></div>
        {msg?.err && <p className="err" role="alert">{msg.err}</p>}{msg?.ok && <p className="ok" role="status">{msg.ok}</p>}
        <button className="btn primary" style={{ width: '100%' }} disabled={busy}>{busy ? 'Sending…' : 'Send reset link'}</button>
      </form>}
      <p className="alt"><Link className="link" href="/signin/">Back to sign in</Link></p>
    </div>
  )
}

export function Reset() {
  const router = useRouter()
  const [ready, setReady] = useState(false)
  const [pw, setPw] = useState('')
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!supabase) return undefined
    supabase.auth.getSession().then(({ data }) => setReady(!!data.session))
    const { data } = supabase.auth.onAuthStateChange((event, s) => { if (event === 'PASSWORD_RECOVERY' || s) setReady(true) })
    return () => data.subscription.unsubscribe()
  }, [])
  const save = async e => {
    e.preventDefault()
    if (busy) return
    if (pw.length < 8) return setMsg({ err: 'Use at least 8 characters.' })
    setBusy(true)
    const { error } = await supabase.auth.updateUser({ password: pw })
    setBusy(false)
    if (error) return setMsg({ err: error.message })
    router.replace('/dashboard/')
  }
  return (
    <div className="auth">
      <h1>Choose a new password</h1>
      {!configured ? <NotConfigured /> : !ready
        ? <p className="sub">Open this page from the link in your reset email. <Link className="link" href="/forgot/">Send a new link</Link></p>
        : <form onSubmit={save} noValidate style={{ marginTop: '1.5rem' }}>
          <div className="fg"><label htmlFor="pw">New password</label>
            <input id="pw" className="in" type="password" autoComplete="new-password" value={pw} onChange={e => setPw(e.target.value)} />
            <div className="hint">At least 8 characters.</div></div>
          {msg?.err && <p className="err" role="alert">{msg.err}</p>}
          <button className="btn primary" style={{ width: '100%' }} disabled={busy}>{busy ? 'Saving…' : 'Save password'}</button>
        </form>}
    </div>
  )
}
