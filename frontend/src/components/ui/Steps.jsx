// frontend/src/components/ui/Steps.jsx
//
// Setting Apex up, as a ring with one segment per step and the steps beside it (Today and
// Settings › Start here). One step is open at a time: the first one still to do, or the one
// you choose. A finished step closes to one line; it can be opened again when it has something
// to show.   steps: [{key, title, note, done, optional, body}]
'use client'
import { useState } from 'react'
import { Check, ChevronDown } from '@/components/icons'
import FitRing from './FitRing'

export default function Steps({ steps, label }) {
  const next = steps.find(s => !s.done && !s.optional) || steps.find(s => !s.done)
  const [chosen, setChosen] = useState(null)            // null: follow the next one to do
  const open = chosen === null ? next?.key : chosen
  const done = steps.filter(s => s.done).length
  return (
    <div className="steps-w">
      <FitRing size="md" segs={steps.map(s => (s.done ? 'on' : s.key === next?.key ? 'flag' : 'off'))} text={`${done}/${steps.length}`} label={`${label}: ${done} of ${steps.length} done`} done={done === steps.length} />
      <ol className="steps-l">
        {steps.map((s, i) => (
          <li key={s.key} className={`stp ${s.done ? 'done' : ''} ${open === s.key ? 'open' : ''} ${s.key === next?.key ? 'next' : ''}`} data-item={s.key} data-step={i + 1}>
            <button type="button" className="stp-h" disabled={!s.body} aria-expanded={s.body ? open === s.key : undefined} onClick={() => setChosen(open === s.key ? '' : s.key)}>
              <span className="stp-n" aria-label={s.done ? 'done' : 'to do'}>{s.done ? <Check weight="bold" /> : i + 1}</span>
              <span className="stp-t"><b>{s.title}</b>{s.note && <small>{s.note}</small>}</span>
              {s.optional && !s.done && <span className="stp-o">Optional</span>}
              {s.body && <ChevronDown className="ic stp-c" aria-hidden="true" />}
            </button>
            {open === s.key && s.body && <div className="stp-b">{s.body}</div>}
          </li>))}
      </ol>
    </div>
  )
}
