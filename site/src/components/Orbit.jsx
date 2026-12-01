// The signature: where Apex looks for jobs (outer ring) and the application systems it
// fills (inner ring), circling the app. Pointing at, focusing or tapping a site pauses the
// rings and says how Apex handles it. Every claim here matches what the app does today.
'use client'
import { useState } from 'react'

const BOARD = 'Job board'
const FEED = 'Public job feed'
const ATS = 'Application system'

const OUTER = [
  { n: 'LinkedIn', k: BOARD, p: 'Searched without a login. You press submit yourself in assist mode, which keeps your account in good standing.' },
  { n: 'Indeed', k: BOARD, p: 'Searched without a login. Assist mode by default: Apex prepares every answer and you apply on the site.' },
  { n: 'Naukri', k: BOARD, p: 'Searched without a login. One-click apply runs in your own signed-in browser.' },
  { n: 'Remotive', k: FEED, p: 'Read straight from the public feed. No login, no key.' },
  { n: 'Himalayas', k: FEED, p: 'Read straight from the public feed. No login, no key.' },
  { n: 'We Work Remotely', k: FEED, p: 'Read straight from the public feed. No login, no key.' },
  { n: 'Hacker News', k: FEED, p: 'The monthly "Who is hiring" thread, read and sorted for you.' },
  { n: 'RemoteOK', k: FEED, p: 'Read straight from the public feed. No login, no key.' },
]
const INNER = [
  { n: 'Greenhouse', k: ATS, p: 'A dedicated filler reads the form field by field, then stops for your review.' },
  { n: 'Lever', k: ATS, p: 'A dedicated filler reads the form field by field, then stops for your review.' },
  { n: 'Workday', k: ATS, p: 'Recognised and filled by the general form filler. Apex tracks how often you approve it as filled.' },
  { n: 'Ashby', k: ATS, p: 'Recognised and filled by the general form filler, with every answer checked by you.' },
  { n: 'SmartRecruiters', k: ATS, p: 'Recognised and filled by the general form filler, with every answer checked by you.' },
]

const place = (i, count, offset = 0) => {
  const a = (i / count) * 2 * Math.PI + offset
  return { left: `${50 + 50 * Math.sin(a)}%`, top: `${50 - 50 * Math.cos(a)}%` }
}

export default function Orbit() {
  const [pick, setPick] = useState(null)
  const sat = (s, style) => (
    <div className="sat" style={style} key={s.n}>
      <button type="button" className={`chip ${pick?.n === s.n ? 'on' : ''}`} onMouseEnter={() => setPick(s)} onFocus={() => setPick(s)}
              onClick={() => setPick(s)} aria-pressed={pick?.n === s.n}>{s.n}</button>
    </div>)
  return (
    <div className="orbit-wrap">
      <div className="orbit" role="group" aria-label="Sites Apex works with">
        <div className="ring">{OUTER.map((s, i) => sat(s, place(i, OUTER.length)))}</div>
        <div className="ring inner">{INNER.map((s, i) => sat(s, place(i, INNER.length, 0.6)))}</div>
        <div className="core"><div><span className="mark" style={{ margin: '0 auto' }}><MarkSvg /></span><small>runs on your computer</small></div></div>
      </div>
      <div className="orbit-info" aria-live="polite">
        {pick ? <>
          <h3>{pick.n}</h3><p className="kind">{pick.k}</p><p>{pick.p}</p>
        </> : <>
          <h3>Pick a site</h3><p className="kind">Outer ring: where it looks. Inner ring: what it fills.</p>
          <p>Apex searches boards and public feeds, then fills the application wherever the role sends you.</p>
        </>}
        <ul className="orbit-list" aria-label="Sites Apex works with">
          {[...OUTER, ...INNER].map(s => <li key={s.n}><button type="button" className={`chip ${pick?.n === s.n ? 'on' : ''}`}
            onClick={() => setPick(s)} aria-pressed={pick?.n === s.n}>{s.n}</button></li>)}
        </ul>
      </div>
    </div>
  )
}

function MarkSvg() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M5 17.5 12 6l7 11.5" /><path d="M8.5 17.5h7" />
    </svg>)
}
