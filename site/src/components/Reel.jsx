'use client'
// The app itself, recorded with example data. The window swings up out of the valley, faces
// you, and keeps drifting while it plays. It plays muted on screen and pauses off it. With
// motion reduced, or Save-Data on, it lies flat and waits for you to press play. Nothing is
// downloaded until it is near. The clip follows the light or dark switch.
import { useEffect, useRef, useState } from 'react'
import { lerp, motionOK, paused, scene, smooth, tick } from '@/film/film'

const src = (theme, ext) => `/reel/reel-${theme}.${ext}`

export default function Reel() {
  const act = useRef(null), ref = useRef(null)
  const [theme, setTheme] = useState('dark')
  const [still, setStill] = useState(true)          // true: show controls, never autoplay

  useEffect(() => {
    const read = () => setTheme(document.documentElement.dataset.theme === 'light' ? 'light' : 'dark')
    read()
    addEventListener('apex-theme', read)
    setStill(!motionOK() || Boolean(navigator.connection?.saveData))
    return () => removeEventListener('apex-theme', read)
  }, [])

  useEffect(() => {
    const v = ref.current
    if (!v || still) return undefined
    let near = false
    const go = () => { if (near && !paused()) v.play().catch(e => { if (e.name === 'NotAllowedError') setStill(true) }); else v.pause() }
    const io = new IntersectionObserver(([e]) => { near = e.isIntersecting; go() }, { threshold: 0.2 })
    io.observe(v); addEventListener('apex-motion', go)
    return () => { io.disconnect(); removeEventListener('apex-motion', go) }
  }, [theme, still])

  useEffect(() => {
    if (!motionOK()) return undefined
    const root = act.current, win = root.querySelector('.reel-frame'), say = root.querySelector('.say')
    let k = 0, drift = 0
    const pose = () => { win.style.transform = `translate3d(0, ${lerp(62, 0, k).toFixed(2)}svh, ${lerp(-500, 0, k).toFixed(0)}px) rotateX(${(lerp(64, 0, k) + Math.sin(drift * 0.7) * 1.6).toFixed(2)}deg) rotateY(${(lerp(-16, 0, k) + Math.sin(drift * 0.5) * 2.6).toFixed(2)}deg) scale(${(lerp(0.72, 1, k)).toFixed(3)})` }
    const off = scene(root, (p, raw) => {
      k = smooth((raw + 0.3) / 0.65)
      const o = smooth((raw + 0.3) / 0.25)
      win.style.opacity = String(o)
      const s = smooth((raw + 0.05) / 0.2); say.style.opacity = String(s); say.dataset.on = String(s); say.style.transform = `translate3d(0, ${lerp(-7, 0, s).toFixed(2)}svh, 0)`
    })
    const offTick = tick((d, t) => { drift = t; pose() })
    return () => { off(); offTick() }
  }, [])

  return (
    <section id="reel" ref={act} data-s="5" className="act act-reel" aria-labelledby="reel-h">
      <div className="stage"><div className="wrap">
        <div className="say wide" data-clear="1">
          <h2 id="reel-h">This is the app itself.</h2>
          <p>Recorded in Apex {'0.1.0'} with example data.</p>
        </div>
        <div className="deep"><figure className="reel-frame">
          <video key={theme} ref={ref} muted loop playsInline preload="none" controls={still} poster={src(theme, 'webp')} width="1280" height="800"
                 aria-label="Recording of Apex: today's list, reviewing a filled application, and the chart of where applications went">
            <source src={src(theme, 'webm')} type="video/webm" />
            <source src={src(theme, 'mp4')} type="video/mp4" />
          </video>
        </figure></div>
      </div></div>
    </section>
  )
}
