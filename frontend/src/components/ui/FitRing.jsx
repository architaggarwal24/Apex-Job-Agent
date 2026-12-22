// frontend/src/components/ui/FitRing.jsx
//
// The ring round the fit score. With a review packet it has one segment per field the agent
// filled: ink = sure, amber = check this one. Without one, 20 segments show the score
// itself (outlined when it is only the instant keyword match). `done` closes the gaps and
// turns it green. For anything else that is counted in parts, pass `segs` (on, flag, off),
// `text` for the middle and `label` for screen readers. `active` thickens the segment of the field being looked at.
'use client'

const MAX = 48        // more fields than this share segments, or the gaps would close up

export function segmentsFor(fields, score) {
  if (fields?.length) {
    const n = Math.min(MAX, fields.length)
    return Array.from({ length: n }, (_, i) => {
      const part = fields.slice(Math.floor((i * fields.length) / n), Math.floor(((i + 1) * fields.length) / n))
      return part.some(f => f.flagged) ? 'flag' : 'on'
    })
  }
  const on = typeof score === 'number' ? Math.round(Math.max(0, Math.min(100, score)) / 5) : 0
  return Array.from({ length: 20 }, (_, i) => (i < on ? 'on' : 'off'))
}

export default function FitRing({ score, fields, active = -1, done = false, quick = false, size = 'lg', segs: given, text, label, children }) {
  const segs = given || segmentsFor(fields, score)
  const n = segs.length
  const gap = n > 1 ? Math.min(0.28, 0.1 + n * 0.006) : 0
  const words = fields?.length ? `, ${fields.length} fields filled, ${fields.filter(f => f.flagged).length} to check` : ''
  return (
    <div className={`ring ${size} ${done ? 'done' : ''} ${quick ? 'quick' : ''}`} role="img" aria-label={label || `Fit ${score ?? 'not scored'}${words}`}>
      <svg viewBox="0 0 100 100" aria-hidden="true">
        {segs.map((s, i) => (
          <circle key={i} className={`seg ${s} ${i === active ? 'act' : ''}`} cx="50" cy="50" r="45" pathLength={n} strokeDasharray={`${done ? 1.02 : 1 - gap} ${n}`}
                  strokeDashoffset={-i - (done ? 0 : gap / 2)} style={{ '--i': i }} />))}
      </svg>
      <div className="ring-in" aria-hidden="true"><b>{text ?? score ?? '–'}</b>{children && <span>{children}</span>}</div>
    </div>
  )
}
