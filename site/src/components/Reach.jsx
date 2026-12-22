'use client'
// How far it reaches: every system it can fill, by name, on three belts that never stop and
// run faster the faster you scroll. The names are also one plain list for screen readers.
import { useEffect, useRef } from 'react'
import Flap, { flapTo } from '@/film/Flap'
import { APPLY_SITES, FACTS } from '@/lib/site'
import { motionOK, scene, tick } from '@/film/film'

const ROWS = [0, 1, 2].map(r => APPLY_SITES.filter((_, i) => i % 3 === r))

export default function Reach() {
  const act = useRef(null)
  useEffect(() => {
    if (!motionOK()) return undefined
    const root = act.current, belts = [...root.querySelectorAll('.belt-in')], n = root.querySelector('.reach-n .flap')
    const x = belts.map(() => 0); let seen = false, shown = false
    const off = scene(root, (p, raw) => { seen = raw > -1.5 && raw < 2.5; const r = root.getBoundingClientRect(), on = r.top < innerHeight * 0.6 && r.bottom > 0; if (on !== shown) { shown = on; flapTo(n, on ? String(FACTS.sites) : '00', { spins: 9 }) } })
    const offTick = tick((d, t, v) => {
      if (!seen) return
      belts.forEach((b, i) => {
        const w = b.scrollWidth / 2, dir = i % 2 ? 1 : -1
        x[i] = (x[i] + dir * d * (70 + i * 18 + Math.min(1400, Math.abs(v) * 700)) + w * 4) % w
        b.style.transform = `translate3d(${(x[i] - w).toFixed(1)}px, 0, 0) skewX(${(Math.max(-9, Math.min(9, v * -4))).toFixed(2)}deg)`
      })
    })
    return () => { off(); offTick() }
  }, [])
  return (
    <section ref={act} data-s="6" className="reach" aria-labelledby="reach-h">
      <div className="wrap reach-top" data-clear="1">
        <p className="reach-n"><Flap text={String(FACTS.sites)} len={2} /></p>
        <h2 id="reach-h">application systems and job boards it can fill. Anywhere else, it stops before typing a thing.<sup><a href="#fn-2" aria-label="Note 2">2</a></sup></h2>
      </div>
      <p className="sr">{APPLY_SITES.join(', ')}.</p>
      <div className="belts" data-clear=".95" aria-hidden="true">
        {ROWS.map((row, r) => <div className="belt" key={r}><div className="belt-in">{[0, 1].map(k => <span key={k}>{row.concat(row).map((t, i) => <b key={i}>{t}</b>)}</span>)}</div></div>)}
      </div>
    </section>
  )
}
