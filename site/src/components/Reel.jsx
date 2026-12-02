'use client'
// The app itself, recorded: Apex 0.1.0 with example data, sorting the Inbox from the keyboard.
// It plays muted while it is on screen and pauses when it leaves. With motion reduced, or
// Save-Data on, it waits for you to press play. Nothing is downloaded until it scrolls into view. The clip follows the light or dark switch.
import { useEffect, useRef, useState } from 'react'

const src = (theme, ext) => `/reel/reel-${theme}.${ext}`

export default function Reel() {
  const ref = useRef(null)
  const [theme, setTheme] = useState('dark')
  const [still, setStill] = useState(true)          // true: show controls, never autoplay

  useEffect(() => {
    const read = () => setTheme(document.documentElement.dataset.theme === 'light' ? 'light' : 'dark')
    read()
    addEventListener('apex-theme', read)
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches || navigator.connection?.saveData
    setStill(Boolean(calm))
    return () => removeEventListener('apex-theme', read)
  }, [])

  useEffect(() => {
    const v = ref.current
    if (!v || still) return undefined
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) v.play().catch(() => setStill(true))
      else v.pause()
    }, { threshold: 0.35 })
    io.observe(v)
    return () => io.disconnect()
  }, [theme, still])

  return (
    <section id="reel" className="reel grid12" aria-labelledby="reel-h">
      <div className="say">
        <h2 id="reel-h">This is the app itself.</h2>
        <p>Recorded in Apex 0.1.0 with example data: skipping, saving for later and undoing from the keyboard, then opening a role.</p>
      </div>
      <figure className="reel-frame">
        <video key={theme} ref={ref} muted loop playsInline preload="none" controls={still}
               poster={src(theme, 'webp')} width="1280" height="800"
               aria-label="Recording of Apex sorting the Inbox from the keyboard">
          <source src={src(theme, 'webm')} type="video/webm" />
          <source src={src(theme, 'mp4')} type="video/mp4" />
        </video>
      </figure>
    </section>
  )
}
