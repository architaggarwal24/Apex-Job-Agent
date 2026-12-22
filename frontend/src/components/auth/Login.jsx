// frontend/src/components/auth/Login.jsx
//
// Rendered directly by AppShell (not a separate route/page) when
// GET /api/auth/me comes back unauthenticated. Keeping this inside the
// same app — rather than a standalone login.html — is the whole point
// of "one frontend": there's exactly one place this UI is defined.
//
// The left side shows what Apex actually does, as the one moving thing on the page: an
// application fills in field by field, the ring gains a segment for each (amber for the one
// an AI wrote), and it stops at the key that only you press. Nothing else animates.
'use client'
import { useState } from 'react'
import { motion } from 'motion/react'
import { Send } from '@/components/icons'
import FitRing from '@/components/ui/FitRing'
import LogoMark from '@/components/layout/LogoMark'
import { EASE } from '@/lib/motion'

const PACKET = [
  { k: 'Full name', v: 'Your name', src: 'Profile' },
  { k: 'Email', v: 'you@example.com', src: 'Profile' },
  { k: 'Notice period', v: '30 days', src: 'Saved answer' },
  { k: 'Expected salary', v: '₹28 LPA', src: 'Saved answer' },
  { k: 'Why this role?', v: 'I build reliable APIs and want to…', src: 'Written by AI', ai: true },
]

const rows = { hidden: {}, show: { transition: { staggerChildren: 0.32, delayChildren: 0.5 } } }
const row = { hidden: { opacity: 0, x: -6 }, show: { opacity: 1, x: 0, transition: { duration: 0.35, ease: EASE } } }

export default function Login({ onAuthed, signupOpen }) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [pw, setPw] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async e => {
    e?.preventDefault()
    if (!email || !pw) { setMsg('Enter your email and password.'); return }
    setBusy(true); setMsg('')
    try {
      const r = await fetch(`/api/auth/${mode}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password: pw }),
      })
      const j = await r.json().catch(() => ({}))
      if (r.ok) { onAuthed(j); return }
      setMsg(j.detail || 'That did not work. Check your details and try again.')
    } catch { setMsg('Apex is not reachable. Check that the server is running.') }
    setBusy(false)
  }

  const signup = mode === 'signup'
  return (
    <div className="login-shell">
      <section className="login-side" aria-label="About Apex">
        <div className="logo"><LogoMark /><span>Apex</span></div>
        <div>
          <h1>Applications filled for you. Sent only when you approve.</h1>
          <p className="lead">Apex finds roles that fit, fills each application from your profile and saved answers,
            and shows you every field before anything leaves your computer.</p>
          <motion.div className="lp" aria-hidden="true" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: EASE }}>
            <div className="lp-ring"><FitRing size="md" score={86} segs={PACKET.map(f => (f.ai ? 'flag' : 'on'))} /></div>
            <div className="lp-main">
              <b className="lp-t">Backend Engineer</b>
              <motion.div variants={rows} initial="hidden" animate="show">
                {PACKET.map(f => (
                  <motion.div key={f.k} className={`lp-row ${f.ai ? 'flag' : ''}`} variants={row}>
                    <span className="k">{f.k}</span><span className="v">{f.v}</span><span className="s">{f.src}</span>
                  </motion.div>))}
              </motion.div>
              <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.5 + PACKET.length * 0.32, duration: 0.3 }}>
                <span className="key call lp-key"><span className="key-top"><Send weight="fill" /><span className="key-k">A</span></span><span className="key-l">Approve and send</span></span></motion.div>
            </div>
          </motion.div>
        </div>
        <p className="login-foot">Runs on your own computer. Your resume, answers and job-site logins stay there.</p>
      </section>

      <main className="login-main">
        <form className="login-card" onSubmit={submit} noValidate>
          <div className="logo"><LogoMark /><span>Apex</span></div>
          <h2>{signup ? 'Create your account' : 'Sign in to Apex'}</h2>
          <p className="sub">{signup ? 'The first account on this computer becomes the owner.' : 'Pick up where you left off.'}</p>

          <div className="fg">
            <label htmlFor="login-email">Email</label>
            <input id="login-email" className="in" type="email" autoComplete="email" autoFocus value={email}
              onChange={e => setEmail(e.target.value)} />
          </div>
          <div className="fg">
            <label htmlFor="login-pw">Password</label>
            <input id="login-pw" className="in" type="password" value={pw}
              autoComplete={signup ? 'new-password' : 'current-password'}
              onChange={e => setPw(e.target.value)} />
            {signup && <div className="hint">At least 8 characters.</div>}
          </div>

          {msg && <div className="fg msg-err" role="alert">{msg}</div>}

          <button type="submit" className="btn primary" style={{ width: '100%' }} disabled={busy}>
            {busy ? (signup ? 'Creating it' : 'Signing in') : signup ? 'Create account' : 'Sign in'}
          </button>

          {signupOpen && (
            <p className="login-alt">
              {signup ? (
                <>Already have an account? <button type="button" className="link-btn" onClick={() => { setMode('login'); setMsg('') }}>Sign in</button></>
              ) : (
                <>No account yet? <button type="button" className="link-btn" onClick={() => { setMode('signup'); setMsg('') }}>Create one</button></>
              )}
            </p>
          )}
        </form>
      </main>
    </div>
  )
}
