'use client'
// The ending: dawn. Every slip the page has thrown around flies home and becomes the mark,
// lamp and all, standing over the valley. Under it, one line and the download. It holds.
import { Fragment, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import Mark from './Mark'
import { FACTS, SITE, downloads } from '@/lib/site'
import { lerp, motionOK, scene, smooth } from '@/film/film'

export default function Close() {
  const files = downloads()
  const [pick, setPick] = useState(files[0]?.id)
  const chosen = files.find(f => f.id === pick) || files[0]
  const act = useRef(null)
  useEffect(() => {
    if (!motionOK()) return undefined
    const say = act.current.querySelector('.close-say'), words = [...act.current.querySelectorAll('.close-h > span > span')], rest = act.current.querySelector('.close-do')
    return scene(act.current, p => {
      words.forEach((w, i) => { w.style.transform = `translateY(${lerp(112, 0, smooth((p - 0.42 - i * 0.08) / 0.2)).toFixed(1)}%)` })
      const k = smooth((p - 0.62) / 0.16)
      rest.style.opacity = String(k); rest.style.pointerEvents = k < 0.3 ? 'none' : ''
      say.dataset.on = String(smooth((p - 0.4) / 0.2))
    })
  }, [])
  return (
    <section id="close" ref={act} data-s="8" data-at="0.92" className="act act-close" aria-labelledby="close-h">
      <div className="stage">
        <Mark />
        <div className="close-say" data-clear=".9">
          <h2 id="close-h" className="close-h">{['Start', 'the', 'search.'].map(w => <Fragment key={w}><span><span>{w}</span></span>{' '}</Fragment>)}</h2>
          <div className="close-do">
            {files.length > 1 && (
              <fieldset className="close-pick">
                <legend className="sr">Installer</legend>
                {files.map(f => (
                  <label key={f.id} className={`choice ${pick === f.id ? 'on' : ''}`}>
                    <input type="radio" name="installer" value={f.id} checked={pick === f.id} onChange={() => setPick(f.id)} />
                    {f.label}
                  </label>
                ))}
              </fieldset>
            )}
            {chosen
              ? <a className="btn primary lg" href={chosen.href}>Download for Windows</a>
              : <Link className="btn primary lg" href="/signup/">Join the early access</Link>}
            <p className="mut">{SITE.price ? `${SITE.price}, version ${SITE.version}` : `Version ${SITE.version}`}, for {FACTS.windows}.</p>
          </div>
        </div>
      </div>
    </section>
  )
}
