// frontend/src/components/layout/AppShell.jsx
'use client'
import { useCallback, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { AnimatePresence, motion } from 'motion/react'
import { BarChart3, FileText, KanbanSquare, LogOut, MessageCircleQuestionMark, Moon, More, Search, Settings2, SpeakerHigh, SpeakerSlash, Sun, Sunrise, UserRound } from '@/components/icons'
import { api } from '@/lib/api'
import { PrefsContext } from '@/lib/theme'
import { DEFAULT_PREFS, THEME_IDS, applyPrefs, loadPrefs, savePrefs, systemPrefersDark } from '@/lib/prefs'
import { Motion, spring } from '@/lib/motion'
import { setSound, unlock } from '@/lib/sound'
import { useAgent } from '@/lib/agent'
import Login from '@/components/auth/Login'
import LogoMark from './LogoMark'
import LiveStrip from './LiveStrip'
import { SearchBar } from './SearchProgress'
import CommandPalette from './CommandPalette'
import { useToast } from '@/lib/toast'
import { useModKey } from '@/lib/keys'

// Order matters — this is the order in the top bar. The old /jobs, /apply, /tracking
// and /setup URLs redirect to these pages (server/static_shell.py LEGACY_REDIRECTS).
const NAV = [
  { href: '/', label: 'Today' },
  { href: '/applications', label: 'Applications' },
  { href: '/questions', label: 'Questions' },
  { href: '/insights', label: 'Insights' },
  { href: '/profile', label: 'Profile' },
  { href: '/resume', label: 'Resume' },
  { href: '/settings', label: 'Settings' },
]
// Where a page's link lands when that is not its bare URL: Applications opens on the whole board.
const LANDS = { '/applications': '/applications?view=all' }
// The phone's tab bar: four pages, and a More menu with the rest.
const PHONE = ['/', '/applications', '/questions', '/resume']
const ICONS = { '/': Sunrise, '/applications': KanbanSquare, '/questions': MessageCircleQuestionMark, '/insights': BarChart3, '/profile': UserRound, '/resume': FileText, '/settings': Settings2 }
// Pages laid out edge to edge at full height (their own panes scroll), not as a centred column.
const FULL_BLEED = ['/applications']

// With `trailingSlash` in the production export, pathname is "/applications/".
const normalize = p => (p.length > 1 ? p.replace(/\/+$/, '') : p)

const land = href => LANDS[href] || href

// A small menu that closes on a click outside, Escape, or a choice.
function Menu({ label, button, children, className = '' }) {
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    if (!open) return undefined
    const away = e => { if (!box.current?.contains(e.target)) setOpen(false) }
    const esc = e => { if (e.key === 'Escape') { e.stopPropagation(); setOpen(false); box.current?.querySelector('button')?.focus() } }
    document.addEventListener('pointerdown', away); document.addEventListener('keydown', esc, true)
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', esc, true) }
  }, [open])
  return (
    <div className="menu-wrap" ref={box}>
      <button className={className} aria-label={label} aria-expanded={open} onClick={() => setOpen(o => !o)}>{button}</button>
      <AnimatePresence>{open && <motion.div className="menu glass" onClick={() => setOpen(false)}
        initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1, transition: { duration: 0.16 } }} exit={{ opacity: 0, scale: 0.98, transition: { duration: 0.08 } }}>{children}</motion.div>}</AnimatePresence>
    </div>
  )
}

const Badge = ({ n, what }) => (n > 0 ? <span className="nav-n" aria-label={`${n} ${what}`}>{n > 99 ? '99+' : n}</span> : null)

// The bar itself, only once you are signed in (its live data needs an account).
function TopBar({ pathname, mod, auth, prefs, setPref, toggleTheme, shown, logout, openPalette }) {
  const agent = useAgent()
  const muted = prefs.sound === 'off'
  const count = { '/applications': [agent?.calls || 0, 'waiting for you'], '/questions': [agent?.questions || 0, 'to answer'] }
  const toggleSound = () => setPref('sound', muted ? 'on' : 'off')
  const extras = <>
    <button onClick={toggleSound}>{muted ? <SpeakerSlash /> : <SpeakerHigh />}{muted ? 'Turn sound on' : 'Turn sound off'}</button>
    <button onClick={toggleTheme}>{shown === 'dark' ? <Sun /> : <Moon />}{shown === 'dark' ? 'Light theme' : 'Dark theme'}</button>
    <button className="danger" onClick={logout}><LogOut />Sign out</button>
  </>
  const link = (n, icon) => {
    const on = pathname === n.href
    const Icon = ICONS[n.href]
    return (
      <Link key={n.href} className={`${icon ? '' : 'nav'} ${on ? 'active' : ''}`} href={land(n.href)} aria-current={on ? 'page' : undefined}>
        {icon && <Icon weight={on ? 'fill' : 'regular'} className="ic" aria-hidden="true" />}
        {!icon && on && <motion.span layoutId="nav-pill" className="nav-pill" transition={spring} aria-hidden="true" />}
        <span>{n.label}</span>{count[n.href] && <Badge n={count[n.href][0]} what={count[n.href][1]} />}
      </Link>)
  }
  return (
    <>
      <header className="bar-top">
        <Link className="logo" href="/" aria-label="Apex, Today"><LogoMark /><span>Apex</span></Link>
        <nav className="nav-top" aria-label="Main">{NAV.map(n => link(n, false))}</nav>
        <div className="bar-end">
          <LiveStrip />
          <button className="tool find" onClick={openPalette} aria-label="Open the command palette" title={`Jump to anything (${mod} K)`}
                  aria-keyshortcuts={mod === '⌘' ? 'Meta+K' : 'Control+K'}><Search className="ic" aria-hidden="true" /><kbd>{mod} K</kbd></button>
          <button className="tool only-wide" onClick={toggleSound} title={muted ? 'Sound is off' : 'Sound is on'} aria-label="Sound" aria-pressed={!muted}>
            {muted ? <SpeakerSlash className="ic" /> : <SpeakerHigh className="ic" />}</button>
          <button className="tool only-wide" onClick={toggleTheme} title={shown === 'dark' ? 'Switch to light' : 'Switch to dark'}
                  aria-label={shown === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}>{shown === 'dark' ? <Sun className="ic" /> : <Moon className="ic" />}</button>
          <Menu label="Account" className="tool" button={<span className="av" aria-hidden="true">{(auth.email || '?').trim()[0] || '?'}</span>}>
            <div className="em" title={auth.email}>{auth.email}</div>{extras}</Menu>
        </div>
      </header>
      <nav className="tabbar glass" aria-label="Main">
        {NAV.filter(n => PHONE.includes(n.href)).map(n => link(n, true))}
        <Menu label="More pages" className={PHONE.includes(pathname) ? '' : 'active'} button={<><More className="ic" weight={PHONE.includes(pathname) ? 'regular' : 'fill'} aria-hidden="true" /><span>More</span></>}>
          <div className="em">{auth.email}</div>
          {NAV.filter(n => !PHONE.includes(n.href)).map(n => { const Icon = ICONS[n.href]; return <Link key={n.href} href={land(n.href)} className={pathname === n.href ? 'active' : ''}><Icon className="ic" />{n.label}</Link> })}
          {extras}</Menu>
      </nav>
    </>
  )
}

export default function AppShell({ children }) {
  const pathname = normalize(usePathname() || '/')
  const mod = useModKey()
  const [auth, setAuth] = useState(null)     // null = still checking
  const [prefs, setPrefs] = useState(DEFAULT_PREFS)
  const prefsRef = useRef(prefs)

  const apply = p => applyPrefs(p, document.documentElement, THEME_IDS, systemPrefersDark())   // same function the pre-paint script runs

  // The pre-paint script in layout.jsx already applied the saved preferences to
  // <html>; read them back so the Settings controls agree with what's on screen.
  useEffect(() => { const p = loadPrefs(); prefsRef.current = p; setPrefs(p) }, [])
  // "Follow system" follows the OS while the page is open.
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return undefined
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const on = () => { if (prefsRef.current.theme === 'system') apply(prefsRef.current) }
    mq.addEventListener?.('change', on)
    return () => mq.removeEventListener?.('change', on)
  }, [])

  // Sound starts on the first click or key press (browsers allow it no earlier).
  useEffect(() => { setSound(prefs.sound) }, [prefs.sound])
  useEffect(() => {
    const go = () => unlock()
    window.addEventListener('pointerdown', go, { once: true, capture: true }); window.addEventListener('keydown', go, { once: true, capture: true })
    return () => { window.removeEventListener('pointerdown', go, true); window.removeEventListener('keydown', go, true) }
  }, [])

  const commit = useCallback(next => {
    prefsRef.current = next
    setPrefs(next)
    apply(next)
    savePrefs(next)
  }, [])
  const setPref = useCallback((key, value) => commit({ ...prefsRef.current, [key]: value }), [commit])
  // "Reset" restores the appearance OPTIONS; the chosen theme itself is kept.
  const resetPrefs = useCallback(() => commit({ ...DEFAULT_PREFS, theme: prefsRef.current.theme }), [commit])

  const checkAuth = useCallback(
    () => api('/api/auth/me').then(setAuth).catch(() => setAuth({ authenticated: false })), [])
  useEffect(() => { checkAuth() }, [checkAuth])

  const logout = async () => { await fetch('/api/auth/logout', { method: 'POST' }); checkAuth() }

  // Ctrl+K / ⌘K opens the command palette from anywhere, even while typing.
  const [palette, setPalette] = useState(false)
  useEffect(() => {
    const onKey = e => { if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === 'k') { e.preventDefault(); setPalette(p => !p) } }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  const note = useToast()
  const closePalette = useCallback(() => setPalette(false), [])

  if (auth === null) return null
  if (!auth.authenticated) return <Motion motion={prefs.motion}><Login onAuthed={checkAuth} signupOpen={auth.signup_open} /></Motion>

  const shown = typeof document !== 'undefined' ? document.documentElement.dataset.theme : 'dark'
  const toggleTheme = () => setPref('theme', shown === 'dark' ? 'light' : 'dark')
  const full = FULL_BLEED.includes(pathname)
  return (
    <PrefsContext.Provider value={{ prefs, setPref, resetPrefs }}>
      <Motion motion={prefs.motion}>
        <div className="shell">
          <TopBar pathname={pathname} mod={mod} auth={auth} prefs={prefs} setPref={setPref} toggleTheme={toggleTheme} shown={shown} logout={logout} openPalette={() => setPalette(true)} />
          <main className={`main ${full ? 'full' : ''}`}><SearchBar />{children}</main>
        </div>
        <CommandPalette open={palette} onClose={closePalette} owner={!!auth.owner} theme={shown}
                        onTheme={t => setPref('theme', t)} onSignOut={logout} />
        <AnimatePresence>{note && <motion.div key={note.at} className={`toast glass app-toast ${note.ok ? 'ok' : 'err'}`} role="status" data-app-toast
          initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, transition: { duration: 0.12 } }}>{note.text}</motion.div>}</AnimatePresence>
      </Motion>
    </PrefsContext.Provider>
  )
}
