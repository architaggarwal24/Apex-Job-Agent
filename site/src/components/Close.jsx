'use client'
// The ending: the mark comes back and writes the name again (the moving copy is <Thread>;
// the still one here is for reduced motion and no JavaScript), with the download under it.
import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { WordmarkSVG } from './Wordmark'
import { FACTS, SITE, downloads } from '@/lib/site'
import { motionOK, track } from '@/lib/scroll'

export default function Close() {
  const files = downloads()
  const [pick, setPick] = useState(files[0]?.id)
  const chosen = files.find(f => f.id === pick) || files[0]
  const act = useRef(null)
  useEffect(() => {
    if (!motionOK()) return undefined
    const el = act.current
    let on = null
    // the line and the button arrive once the name has finished writing itself
    return track(el, 'pin', p => { const now = p > 0.5; if (now !== on) { on = now; el.classList.toggle('shown', now) } })
  }, [])
  return (
    <section id="close" ref={act} className="act act-close" aria-labelledby="close-h">
      <div className="stage">
        <WordmarkSVG className="word close-word" />
        <div className="close-say">
          <h2 id="close-h" className="sr">Get Apex</h2>
          <p className="close-line">{SITE.price ? `${SITE.price}, version ${SITE.version}` : `Version ${SITE.version}`}, for {FACTS.windows}.</p>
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
        </div>
      </div>
    </section>
  )
}
