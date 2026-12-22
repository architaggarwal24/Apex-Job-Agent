// frontend/src/components/applications/Trail.jsx
//
// What has happened to one application so far, oldest first, ending where it is now
// (lib/board.js trailOf). The full record, step by step, is the panel's Timeline tab.
'use client'
import { clock, trailOf } from '@/lib/board'

export default function Trail({ app, fields = 0, limit = 5 }) {
  const all = trailOf(app, fields)
  const items = all.length > limit ? [all[0], ...all.slice(1 - limit)] : all
  return (
    <ol className="trail" aria-label="What has happened so far">
      {items.map(t => (
        <li key={t.key} className={t.now ? 'now' : ''} data-stage={t.now ? app.stage : undefined}>
          <span className="tr-t">{t.text}{t.sub && <small>{t.sub}</small>}</span>
          <time>{t.now && !t.at ? 'now' : clock(t.at)}</time>
        </li>))}
    </ol>
  )
}
