'use client'
// The opening: three promises, set as large as the screen allows, with the valley moving
// behind them. Scrolling flies the camera through the words: each line leaves at its own speed.
import { Fragment, useEffect, useRef } from 'react'
import Link from 'next/link'
import { FACTS, SITE, downloads } from '@/lib/site'
import { motionOK, scene, smooth } from '@/film/film'

const LINES = ['Finds the jobs.', 'Fills the applications.', 'Waits for your yes.']

export default function Opening() {
  const act = useRef(null)
  const [main] = downloads()
  useEffect(() => {
    if (!motionOK()) return undefined
    const lines = [...act.current.querySelectorAll('.big-l')], say = act.current.querySelector('.opening-say'), words = act.current.querySelector('.opening-words')
    return scene(act.current, (p, raw) => {
      lines.forEach((l, i) => {
        const k = smooth((p - 0.06 - i * 0.07) / 0.62)
        l.style.transform = k ? `translate3d(${(k * (i === 1 ? 26 : -30)).toFixed(2)}vw, ${(-k * (34 - i * 12)).toFixed(2)}svh, 0) scale(${(1 + k * (1.1 + i * 0.35)).toFixed(3)})` : ''
        l.style.opacity = String(1 - smooth((k - 0.35) / 0.5))
      })
      const o = 1 - smooth(p / 0.3)
      say.style.opacity = String(o); say.style.pointerEvents = o < 0.3 ? 'none' : ''
      words.dataset.on = String(raw > 1 ? 0 : 1 - smooth((p - 0.1) / 0.5))
    })
  }, [])
  return (
    <section ref={act} data-s="0" data-at="0" className="act act-open" aria-labelledby="opening-h">
      <div className="stage">
        <div className="near" aria-hidden="true">{[0, 1, 2, 3].map(i => <i key={i} />)}</div>
        <div className="wrap opening-words" data-clear=".7">
          <h1 id="opening-h" className="big">
            {LINES.map((l, i) => (
              <span className="big-l" key={l}>{l.split(' ').map((w, j) => <Fragment key={j}><span className="big-w"><span style={{ '--i': i * 3 + j }}>{w}</span></span>{' '}</Fragment>)}</span>))}
          </h1>
          <div className="opening-say">
            <p>Apex is a job-search agent that runs on your own computer.</p>
            <div className="opening-act">
              {main
                ? <a className="btn primary lg" href={main.href}>Download for Windows</a>
                : <Link className="btn primary lg" href="/signup/">Join the early access</Link>}
              <span className="mut">{SITE.price ? `${SITE.price} for ` : 'For '}{FACTS.windows}</span>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
