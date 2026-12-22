// frontend/src/components/applications/BoardAll.jsx
//
// The whole board (?view=all): every application, grouped by who has the next move, with
// yours first. Each row says why it is there. When a stage changes, the label turns over
// and the row travels to its new group. Long groups show their first rows; "Show all"
// opens the rest. Grouping, labels and reasons come from lib/board.js.
'use client'
import { motion } from 'motion/react'
import { spring } from '@/lib/motion'
import { clock, flapOf, toneOf, whyOf } from '@/lib/board'
import { fitOf } from '@/lib/filters'
import Flap from '@/components/ui/Flap'

const SHORT = { new: 6, sent: 6, off: 4 }
export const visibleRows = (g, open) => (open.has(g.key) ? g.rows : g.rows.slice(0, SHORT[g.key] || 100))

export default function BoardAll({ groups, open, onExpand, onTriage, cursor, openId, onOpen, empty }) {
  if (!groups.length) return <div className="il-empty">{empty}</div>
  return (
    <div className="brd" aria-label="Every application, by stage">
      {groups.map(g => {
        const rows = visibleRows(g, open)
        return (
          <section key={g.key} className={`grp t-${g.tone}`} data-group={g.key} aria-label={`${g.label}, ${g.rows.length}`}>
            <header className="grp-h"><i className="sq" aria-hidden="true" /><h2>{g.label}</h2><span className="grp-n">{g.rows.length}</span>
              {g.key === 'new' && <button className="link-btn" onClick={onTriage}>Go through them one by one</button>}</header>
            {rows.map(a => (
              <motion.button layout="position" layoutId={`row-${a.job_id}`} transition={spring} key={a.job_id} id={`card-${a.job_id}`} type="button"
                   className={`brow t-${toneOf(a.stage)} ${cursor === a.job_id ? 'cursor' : ''} ${openId === a.job_id ? 'open' : ''}`} aria-pressed={openId === a.job_id} onClick={() => onOpen(a.job_id)}>
                <span className={`b-fit ${a.fit_kind === 'quick' ? 'quick' : ''}`} title={a.fit_kind === 'quick' ? 'Quick match from keywords' : 'Fit score'}>{fitOf(a) ?? '–'}</span>
                <span className="b-main"><b>{a.title}</b><small>{a.company}{a.location ? `, ${a.location}` : ''}</small></span>
                <span className="b-why">{whyOf(a)}</span>
                <Flap id={a.job_id} tone={toneOf(a.stage)} live={a.stage === 'preparing'}>{flapOf(a)}</Flap>
                <time className="b-time">{clock(a.stage_entered_at || a.found_at)}</time>
              </motion.button>))}
            {rows.length < g.rows.length && <button className="grp-more" onClick={() => onExpand(g.key)}>Show all {g.rows.length}</button>}
          </section>)
      })}
    </div>
  )
}
