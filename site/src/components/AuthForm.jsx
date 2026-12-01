// Sign in and create account: one form, two modes. Supabase handles passwords, email
// confirmation and rate limits; the site never sees a password after this request.
'use client'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { configured, supabase } from '@/lib/supabase'
import NotConfigured from './NotConfigured'

export default function AuthForm({ mode }) {
  const router = useRouter()
  const signup = mode === 'signup'
  const [email, setEmail] = useState('')
  const [pw, setPw] = useState('')
  const [name, setName] = useState('')
  const [agree, setAgree] = useState(false)
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    supabase?.auth.getSession().then(({ data }) => { if (data.session) router.replace('/dashboard/') })
  }, [router])

  const submit = async e => {
    e.preventDefault()
    if (busy) return
    setMsg(null)
    if (!email || !pw) return setMsg({ err: 'Enter your email and password.' })
    if (signup && pw.length < 8) return setMsg({ err: 'Use at least 8 characters for the password.' })
    if (signup && !agree) return setMsg({ err: 'Accept the terms and privacy policy to create an account.' })
    setBusy(true)
    const res = signup
      ? await supabase.auth.signUp({ email, password: pw, options: { data: { display_name: name.trim().slice(0, 80) },
          emailRedirectTo: `${window.location.origin}/dashboard/` } })
      : await supabase.auth.signInWithPassword({ email, password: pw })
    setBusy(false)
    if (res.error) return setMsg({ err: res.error.message })
    if (signup && !res.data.session) return setMsg({ ok: `Check ${email} for a link to confirm your account.` })
    router.replace('/dashboard/')
  }

  return (
    <div className="auth">
      <h1>{signup ? 'Create your Apex account' : 'Sign in'}</h1>
      <p className="sub">{signup ? 'Use it to download Apex and, if you want, see your job search here.' : 'Welcome back.'}</p>
      {!configured ? <NotConfigured /> : (
        <form onSubmit={submit} noValidate>
          {signup && <div className="fg"><label htmlFor="name">Name</label>
            <input id="name" className="in" autoComplete="name" value={name} onChange={e => setName(e.target.value)} /></div>}
          <div className="fg"><label htmlFor="email">Email</label>
            <input id="email" className="in" type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} /></div>
          <div className="fg"><label htmlFor="pw">Password</label>
            <input id="pw" className="in" type="password" autoComplete={signup ? 'new-password' : 'current-password'} value={pw} onChange={e => setPw(e.target.value)} />
            {signup ? <div className="hint">At least 8 characters.</div>
              : <div className="hint"><Link className="link" href="/forgot/">Forgot your password?</Link></div>}</div>
          {signup && (
            <label className="fg row" style={{ fontSize: '.875rem', color: 'var(--muted)', alignItems: 'flex-start', flexWrap: 'nowrap' }}>
              <input type="checkbox" checked={agree} onChange={e => setAgree(e.target.checked)} style={{ marginTop: '.3rem', accentColor: 'var(--ink)' }} />
              <span>I agree to the <Link className="link" href="/terms/">terms</Link>, the <Link className="link" href="/eula/">licence agreement</Link> and
                the <Link className="link" href="/privacy/">privacy policy</Link>.</span>
            </label>)}
          {msg?.err && <p className="err" role="alert">{msg.err}</p>}
          {msg?.ok && <p className="ok" role="status">{msg.ok}</p>}
          <button className="btn primary" style={{ width: '100%' }} disabled={busy}>
            {busy ? (signup ? 'Creating account…' : 'Signing in…') : signup ? 'Create account' : 'Sign in'}</button>
        </form>)}
      <p className="alt">{signup ? <>Already have an account? <Link className="link" href="/signin/">Sign in</Link></>
        : <>New to Apex? <Link className="link" href="/signup/">Create an account</Link></>}</p>
    </div>
  )
}
