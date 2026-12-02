'use client'
// Act two, the longest: an application form filling itself as you scroll, field by field,
// each answer labelled with where it came from, and a log of what Apex is doing beside it.
// The resting state (no motion, no JavaScript) is the finished form. Example data: the
// candidate, the company and the answers are made up; the sources are the real ones Apex
// uses (your profile, your answer bank, what you said for this job, or written by Apex).
import { useEffect, useRef } from 'react'
import { motionOK, range, track } from '@/lib/scroll'

const FIELDS = [
  { l: 'Full name', v: 'Asha Rao', src: 'From your profile', log: 'Full name: from your profile' },
  { l: 'Email', v: 'asha.rao@example.com', src: 'From your profile', log: 'Email: from your profile' },
  { l: 'Phone', v: '+91 98450 12345', src: 'From your profile', log: 'Phone: from your profile' },
  { l: 'Resume', v: 'resume.pdf', src: 'From your profile', log: 'Resume: resume.pdf attached', file: true },
  { l: 'Notice period', v: '30 days', src: 'From your answers', log: 'Notice period: from your answer bank' },
  { l: 'Expected salary (LPA)', v: '32', src: 'From your answers', log: 'Expected salary: from your answer bank' },
  { l: 'Are you authorised to work in India?', v: 'Yes', src: 'You told Apex', log: 'Work authorisation: what you said for this job', wide: true },
  { l: 'Why do you want to join Brightwell?', v: "I have spent four years building payment APIs in Python, and Brightwell's work on reliable services is the kind of engineering I want to do next.",
    src: 'Written by Apex, 40% sure. Flagged for you.', log: 'Why Brightwell: written by Apex, 40% sure, flagged', wide: true, flag: true },
]
// when each field fills, as a share of the act; the last answer gets the longest stretch
const WIN = [[0.06, 0.13], [0.14, 0.22], [0.23, 0.29], [0.30, 0.35], [0.37, 0.43], [0.44, 0.49], [0.51, 0.56], [0.58, 0.86]]

export default function Form() {
  const act = useRef(null)
  useEffect(() => {
    if (!motionOK()) return undefined
    const root = act.current
    const rows = [...root.querySelectorAll('.fld')]
    const vals = rows.map(r => r.querySelector('.fld-v span'))
    const logs = [...root.querySelectorAll('.log li')]
    const count = root.querySelector('.fill-n')
    const sheet = root.querySelector('.ats-in')
    const frame = root.querySelector('.ats')
    const last = { len: rows.map(() => -1), done: rows.map(() => null), cur: -2, n: -1, shift: -1, logs: logs.map(() => null) }
    const off = track(root, 'pin', p => {
      let n = 0, cur = -1
      rows.forEach((row, i) => {
        const [a, b] = WIN[i]
        const k = range(p, a, b)
        const text = FIELDS[i].v
        const len = FIELDS[i].file ? (k > 0.5 ? text.length : 0) : Math.round(text.length * k)
        if (len !== last.len[i]) { last.len[i] = len; vals[i].textContent = text.slice(0, len) }
        const done = k >= 1
        if (done !== last.done[i]) { last.done[i] = done; row.classList.toggle('done', done) }
        if (done) n++
        if (k > 0 && k < 1) cur = i
      })
      if (cur !== last.cur) {
        last.cur = cur
        rows.forEach((r, i) => r.classList.toggle('typing', i === cur))
      }
      // the log: one line as each field starts, then the opening and closing lines
      logs.forEach((li, j) => {
        const at = j === 0 ? 0.02 : j === logs.length - 1 ? 0.9 : WIN[j - 1][0]
        const on = p >= at
        if (on !== last.logs[j]) { last.logs[j] = on; li.classList.toggle('on', on) }
      })
      if (n !== last.n) { last.n = n; count.textContent = String(n) }
      // on a short screen the form is taller than the window: move it up as it fills
      const extra = Math.max(0, sheet.scrollHeight - frame.clientHeight)
      const shift = Math.round(extra * range(p, 0.2, 0.86))
      if (shift !== last.shift) { last.shift = shift; sheet.style.transform = shift ? `translateY(${-shift}px)` : '' }
    })
    root.classList.add('live')
    return () => { off(); root.classList.remove('live') }
  }, [])

  return (
    <section id="form" ref={act} className="act act-form" aria-labelledby="form-h">
      <div className="stage grid12">
        <div className="say">
          <h2 id="form-h">Then it fills the form from your own answers.</h2>
          <p>Every field shows where its answer came from. Anything Apex wrote itself is flagged for you to check.</p>
          <p className="fill"><span className="fill-n">8</span> of 8 fields filled</p>
          <ol className="log" aria-label="What Apex did">
            <li className="on">Opened the Greenhouse form for Backend Engineer at Brightwell</li>
            {FIELDS.map(f => <li key={f.l} className="on">{f.log}</li>)}
            <li className="on">Stopped. Waiting for your approval.</li>
          </ol>
          <p className="example">Example data</p>
        </div>
        <div className="ats" role="group" aria-label="Example application form, filled by Apex">
          <div className="ats-in">
            <div className="ats-head">
              <span className="ats-logo" aria-hidden="true">B</span>
              <div><p className="ats-co">Brightwell</p><p className="ats-role">Backend Engineer, Pune, hybrid</p></div>
            </div>
            <p className="ats-title">Apply for this job</p>
            <div className="ats-grid">
              {FIELDS.map(f => (
                <div key={f.l} className={`fld done${f.wide ? ' wide' : ''}${f.flag ? ' flag' : ''}${f.file ? ' file' : ''}`}>
                  <p className="fld-l">{f.l}</p>
                  <p className="fld-v"><span>{f.v}</span></p>
                  <p className="fld-src">{f.src}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
