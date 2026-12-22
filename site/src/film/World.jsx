'use client'
// The canvas behind the whole home page. It loads after the words are on screen, and does
// nothing at all with reduced motion, without WebGL, or with Save-Data on: the page keeps
// its plain ground and every scene shows its finished state.
import { useEffect, useRef } from 'react'
import { motionOK, setWorld, start, stop } from './film'

export default function World() {
  const ref = useRef(null)
  useEffect(() => {
    if (!motionOK()) return undefined
    start()
    let world, dead = false
    const small = Math.min(innerWidth, innerHeight) < 700 || (navigator.hardwareConcurrency || 8) <= 4
    const look = now => world?.look(document.documentElement.dataset.theme === 'light' ? 'light' : 'dark', now)
    const onTheme = () => look(false)
    if (!navigator.connection?.saveData) import('./world').then(({ createWorld }) => {
      if (dead || !ref.current) return
      try { world = createWorld(ref.current, { small }) } catch { document.documentElement.classList.add('flat'); return }
      look(true); setWorld(world); ref.current.classList.add('on')
      addEventListener('apex-theme', onTheme)
    }).catch(() => document.documentElement.classList.add('flat'))
    return () => { dead = true; removeEventListener('apex-theme', onTheme); stop(); world?.dispose() }
  }, [])
  return (<><div className="film-size" aria-hidden="true" /><canvas ref={ref} className="film" aria-hidden="true" /></>)
}
