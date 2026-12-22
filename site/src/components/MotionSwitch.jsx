'use client'
// Pause motion: this page never stops moving on its own, so there is always one way to stop it.
// Scrolling still plays the scenes. The choice is remembered.
import { useEffect, useState } from 'react'

export default function MotionSwitch() {
  const [on, setOn] = useState(null)                             // null: nothing moves anyway (reduced motion)
  useEffect(() => { const c = document.documentElement.classList; if (c.contains('moving')) setOn(!c.contains('paused')) }, [])
  if (on === null) return null
  const flip = () => {
    document.documentElement.classList.toggle('paused', on)
    try { localStorage.setItem('apex-motion', on ? 'off' : 'on') } catch {}
    dispatchEvent(new Event('apex-motion')); setOn(!on)
  }
  return (
    <button type="button" className="tool" onClick={flip} aria-label={on ? 'Pause motion' : 'Play motion'} title={on ? 'Pause motion' : 'Play motion'}>
      <svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">{on ? <><rect x="6.5" y="5" width="4" height="14" rx="1" /><rect x="13.5" y="5" width="4" height="14" rx="1" /></> : <path d="M8 5.2v13.6a.6.6 0 0 0 .9.5l10.6-6.8a.6.6 0 0 0 0-1L8.9 4.7a.6.6 0 0 0-.9.5z" />}</svg>
    </button>
  )
}
