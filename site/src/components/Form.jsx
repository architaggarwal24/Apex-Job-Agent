'use client'
// The longest scene: the form fills itself. Each answer leaves the place it is kept (your
// profile, your saved answers, or the model), flies across the screen and lands in its field,
// and the ring gains a segment: ink for yours, amber for the one the AI wrote. Without motion
// it is the finished form. Example data; the sources are the real ones Apex uses.
import { useEffect, useRef } from 'react'
import { lerp, motionOK, range, scene, smooth, tick } from '@/film/film'

const SOURCES = [['profile', 'Your profile'], ['saved', 'Your saved answers'], ['ai', 'Written by the AI']]
const FIELDS = [
  { l: 'Full name', v: 'Asha Rao', from: 'profile' },
  { l: 'Email', v: 'asha.rao@example.com', from: 'profile' },
  { l: 'Phone', v: '+91 98450 12345', from: 'profile' },
  { l: 'Resume', v: 'resume.pdf', from: 'profile' },
  { l: 'Notice period', v: '30 days', from: 'saved' },
  { l: 'Expected salary', v: '₹32 LPA', from: 'saved' },
  { l: 'Are you authorised to work in India?', v: 'Yes', from: 'saved', wide: true },
  { l: 'Why do you want to join Brightwell?', from: 'ai', wide: true, flag: true,
    v: "I have spent four years building payment APIs in Python, and Brightwell's work on reliable services is the kind of engineering I want to do next." },
]
const WIN = [[0.05, 0.15], [0.13, 0.23], [0.21, 0.31], [0.29, 0.39], [0.38, 0.48], [0.46, 0.56], [0.54, 0.64], [0.63, 0.9]]
const N = FIELDS.length
const srcName = f => (f.from === 'ai' ? 'Written by the AI. Check this one.' : SOURCES.find(s => s[0] === f.from)[1])

export default function Form() {
  const act = useRef(null)
  useEffect(() => {
    if (!motionOK()) return undefined
    const root = act.current, stage = root.querySelector('.stage'), sheet = root.querySelector('.ats'), inner = root.querySelector('.ats-in'), say = root.querySelector('.say')
    const rows = [...root.querySelectorAll('.fld')], vals = rows.map(r => r.querySelector('.fld-v span')), segs = [...root.querySelectorAll('.ring circle')], num = root.querySelector('.ring-n b')
    const kept = Object.fromEntries([...root.querySelectorAll('.src')].map(e => [e.dataset.src, e]))
    const flies = [...root.querySelectorAll('.fly')]
    const last = rows.map(() => ''); let tilt = 0, n0 = -1, shift0 = -1
    const mid = (el, box, fx = 0.5) => { const r = el.getBoundingClientRect(); return [r.left - box.left + r.width * fx, r.top - box.top + r.height / 2] }
    const off = scene(root, (p, raw) => {
      const inn = smooth((raw + 0.12) / 0.17), gone = smooth((p - 0.95) / 0.05)
      tilt = 1 - smooth((raw + 0.05) / 0.5)
      sheet.style.setProperty('--z', `${(lerp(-900, 0, inn) + gone * 160).toFixed(0)}px`); sheet.style.setProperty('--ry', `${(tilt * -24).toFixed(2)}deg`); sheet.style.setProperty('--rx', `${(tilt * 10).toFixed(2)}deg`)
      sheet.style.opacity = String(inn * (1 - gone)); sheet.dataset.on = String(inn * (1 - gone))
      say.style.opacity = String(smooth((raw + 0.02) / 0.06) * (1 - gone)); say.style.transform = `translate3d(${((1 - smooth((raw + 0.04) / 0.1)) * -8).toFixed(2)}vw, 0, 0)`; say.dataset.on = say.style.opacity
      let n = 0
      const box = stage.getBoundingClientRect(), active = new Set()
      rows.forEach((row, i) => {
        const f = FIELDS[i], k = range(p, ...WIN[i]), land = f.flag ? 0.22 : 0.72
        const now = k <= 0 ? 'empty' : k < land ? 'coming' : k < 1 ? 'landing' : 'done'
        if (k > 0 && k < land + 0.12) active.add(f.from)
        const fly = flies[i]
        if (k > 0 && k < land) {
          const a = mid(kept[f.from], box, 0.85), b = mid(row.querySelector('.fld-v'), box, f.flag ? 0.2 : 0.35), u = smooth(k / land), arc = Math.sin(u * Math.PI)
          fly.style.opacity = String(Math.min(1, u * 8, (1 - u) * 9))
          fly.style.transform = `translate3d(${lerp(a[0], b[0], u).toFixed(1)}px, ${(lerp(a[1], b[1], u) - arc * 90).toFixed(1)}px, 0) translate(-50%, -50%) rotate(${(arc * (i % 2 ? -11 : 9)).toFixed(1)}deg) scale(${(1 + arc * 0.55).toFixed(3)})`
        } else fly.style.opacity = '0'
        const text = f.flag ? f.v.slice(0, Math.round(f.v.length * range(k, land, 0.98))) : k >= land ? f.v : ''
        if (vals[i].textContent !== text) vals[i].textContent = text
        if (now !== last[i]) { last[i] = now; row.dataset.at = now; segs[i].classList.toggle('on', k >= land) }
        if (k >= land) n++
      })
      for (const s in kept) kept[s].classList.toggle('on', active.has(s))
      if (n !== n0) { n0 = n; num.textContent = `${n}/${N}` }
      const extra = Math.max(0, inner.offsetHeight - sheet.clientHeight), shift = Math.round(extra * smooth((p - 0.3) / 0.4))
      if (shift !== shift0) { shift0 = shift; inner.style.transform = shift ? `translateY(${-shift}px)` : '' }
    })
    const offTick = tick((d, t) => { if (d) sheet.style.setProperty('--fy', `${(Math.sin(t * 0.9) * 7).toFixed(1)}px`), sheet.style.setProperty('--fr', `${(Math.sin(t * 0.6) * 0.9).toFixed(2)}deg`) })
    root.classList.add('live')
    return () => { off(); offTick(); root.classList.remove('live') }
  }, [])
  return (
    <section id="form" ref={act} data-s="2" className="act act-form" aria-labelledby="form-h">
      <div className="stage"><div className="wrap split">
        <div className="say" data-clear="1">
          <h2 id="form-h">Then it fills the form from your own answers.</h2>
          <p className="long">Every field says where its answer came from. Anything the AI wrote is marked for you to check.</p>
          <div className="srcs">
            <svg className="ring" viewBox="0 0 100 100" aria-hidden="true">
              {FIELDS.map((f, i) => <circle key={f.l} className={`on ${f.flag ? 'flag' : ''}`} cx="50" cy="50" r="44" pathLength={N} strokeDasharray={`.86 ${N}`} strokeDashoffset={-i - 0.07} />)}
            </svg>
            <div className="ring-n" aria-hidden="true"><b>{N}/{N}</b></div>
            <ul aria-label="Where the answers come from">{SOURCES.map(([k, t]) => <li key={k} className="src" data-src={k}><i aria-hidden="true" />{t}</li>)}</ul>
          </div>
        </div>
        <div className="deep"><div className="ats" data-clear=".6" role="group" aria-label="Example application form, filled by Apex"><div className="ats-in">
          <div className="ats-head"><div><b>Backend Engineer</b><span className="mut">Brightwell, Pune, hybrid</span></div><span className="mut">Example data</span></div>
          <div className="ats-grid">
            {FIELDS.map(f => (
              <div key={f.l} className={`fld${f.wide ? ' wide' : ''}${f.flag ? ' flag' : ''}`} data-at="done">
                <p className="fld-l">{f.l}</p><p className="fld-v"><span>{f.v}</span></p><p className="fld-src">{srcName(f)}</p>
              </div>))}
          </div>
        </div></div></div>
      </div>
      {FIELDS.map(f => <span key={f.l} className={`fly ${f.flag ? 'flag' : ''}`} aria-hidden="true">{f.flag ? 'Why Brightwell?' : f.v}</span>)}
      </div>
    </section>
  )
}
