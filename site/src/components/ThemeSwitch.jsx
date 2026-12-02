'use client'
// Dark or light, by hand only (the page opens dark). Switching plays one transition: the new
// look opens out from the switch like a light coming on, then the choice is remembered.
// With reduced motion, or a browser without view transitions, it simply changes.
import { useEffect, useState } from 'react'
import { flushSync } from 'react-dom'

export default function ThemeSwitch() {
  const [theme, setTheme] = useState('dark')
  useEffect(() => { setTheme(document.documentElement.dataset.theme === 'light' ? 'light' : 'dark') }, [])
  const next = theme === 'dark' ? 'light' : 'dark'

  const flip = e => {
    const root = document.documentElement
    const apply = () => {
      root.dataset.theme = next
      try { localStorage.setItem('apex-theme', next) } catch {}
      setTheme(next)
      dispatchEvent(new Event('apex-theme'))
    }
    if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return apply()
    const r = e.currentTarget.getBoundingClientRect()
    const x = r.left + r.width / 2, y = r.top + r.height / 2
    root.style.setProperty('--vt-x', `${x}px`)
    root.style.setProperty('--vt-y', `${y}px`)
    root.style.setProperty('--vt-r', `${Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))}px`)
    root.classList.add('vt-theme')
    const t = document.startViewTransition(() => flushSync(apply))
    t.finished.finally(() => root.classList.remove('vt-theme'))
  }

  return (
    <button type="button" className="theme-switch" onClick={flip} aria-label={`Switch to ${next} mode`} title={`Switch to ${next} mode`}>
      <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
        <circle cx="12" cy="12" r="7.5" />
        <path d="M12 4.5a7.5 7.5 0 0 1 0 15z" fill="currentColor" stroke="none" />
      </svg>
      <span>{theme === 'dark' ? 'Dark' : 'Light'}</span>
    </button>
  )
}
