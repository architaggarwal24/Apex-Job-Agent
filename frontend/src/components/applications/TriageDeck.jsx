// frontend/src/components/applications/TriageDeck.jsx
//
// The Inbox as a deck: one job at a time, best fit first. Drag the card right (or →, Q)
// to queue it, left (or ←, X) to skip it, ↓ (L) puts it at the back, ↑ / Enter opens the
// details. Every decision shows at once and can be undone from the toast (Z) - the
// Workspace owns the actions; this component only shows the deck and reports gestures.
//
//   left   the card (its fit as a ring, title, facts, why it fits, the posting's start) and,
//          under it, the keys that decide
//   right  up next, what is queued, what needs you, the live search
'use client'
import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { AnimatePresence, motion, useMotionValue, useTransform } from 'motion/react'
import { FileText, Later, Skip, Tray } from '@/components/icons'
import FitRing from '@/components/ui/FitRing'
import Key from '@/components/ui/Key'
import { api } from '@/lib/api'
import { applyHost, reasonLabel, sourceName } from '@/lib/stages'
import { fitOf } from '@/lib/filters'
import { usePipeline } from '@/lib/pipeline'
import { age } from './InboxList'

const THROW = 140                      // px of drag that counts as a decision
const cache = new Map()               // job_id -> detail (reason, description), shared across renders

function useDetail(id) {
  const [d, setD] = useState(() => (id ? cache.get(id) || null : null))
  useEffect(() => {
    if (!id) return undefined
    if (cache.has(id)) { setD(cache.get(id)); return undefined }
    let live = true
    setD(null)
    api(`/api/applications/${id}`).then(x => { cache.set(id, x); if (live) setD(x) }).catch(() => {})
    return () => { live = false }
  }, [id])
  return d
}

const prefetch = ids => ids.forEach(id => { if (id && !cache.has(id)) api(`/api/applications/${id}`).then(x => cache.set(id, x)).catch(() => {}) })
const snippet = t => String(t || '').replace(/[#*_>`]/g, '').replace(/\s+/g, ' ').trim().slice(0, 700)

function Card({ a, top, dir, onDecide, onOpen }) {
  const x = useMotionValue(0)
  const rotate = useTransform(x, [-320, 0, 320], [-14, 0, 14])
  const queueInk = useTransform(x, [30, THROW], [0, 1])
  const skipInk = useTransform(x, [-THROW, -30], [1, 0])
  const d = useDetail(a.job_id)
  const fit = fitOf(a)
  const form = a.apply_url && a.apply_url !== a.url ? applyHost(a.apply_url) : ''
  const reason = d ? (d.ai_score_reason || d.fit_reason || 'Not scored yet: press Score Inbox for a quick match.') : null
  return (
    <motion.article className="deck-card" data-deck-card={top ? a.job_id : undefined} style={top ? { x, rotate } : undefined}
      drag={top ? 'x' : false} dragSnapToOrigin dragElastic={0.9}
      onDragEnd={(_, info) => { if (info.offset.x > THROW) onDecide('queue'); else if (info.offset.x < -THROW) onDecide('skip') }}
      initial={{ opacity: 0, y: 26, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ x: dir.current * 720, rotate: dir.current * 22, opacity: 0, transition: { duration: 0.32, ease: [0.4, 0, 0.6, 1] } }}
      transition={{ type: 'spring', stiffness: 380, damping: 32 }}>
      {top && <>
        <motion.span className="stamp q" style={{ opacity: queueInk }} aria-hidden="true">Queue</motion.span>
        <motion.span className="stamp s" style={{ opacity: skipInk }} aria-hidden="true">Skip</motion.span>
      </>}
      <div className="dc-side">
        <FitRing score={fit} quick={a.fit_kind === 'quick'}>{a.fit_kind === 'ai' ? 'fit' : a.fit_kind === 'quick' ? 'quick match' : 'not scored'}</FitRing>
      </div>
      <div className="dc-main">
        <p className="dc-co">{a.company}{a.location ? `, ${a.location}` : ''}</p>
        <h2 className="dc-title">{a.title}</h2>
        <dl className="dc-facts">
          {a.salary && <div><dt>Pay</dt><dd>{a.salary}</dd></div>}
          <div><dt>Applies on</dt><dd>{form ? `${form}, no login needed` : sourceName(a.source)}</dd></div>
          <div><dt>{a.posted_at ? 'Posted' : 'Found'}</dt><dd>{a.posted_at ? a.posted_at.slice(0, 10) : age(a.found_at) === 'now' ? 'just now' : `${age(a.found_at)} ago`} on {sourceName(a.source)}</dd></div>
        </dl>
        {reason == null ? <span className="skel" style={{ display: 'block', height: '1.5em' }} /> : <p className="dc-why">{reason}</p>}
        {top && <p className="dc-desc">{d ? (snippet(d.description) || 'No description saved for this posting.') : <span className="skel" style={{ display: 'block', height: '3.5em' }} />}</p>}
      </div>
    </motion.article>
  )
}

function Rail({ apps, onOpen }) {
  const s = usePipeline()
  const queued = apps.filter(a => a.stage === 'queued' || a.stage === 'preparing').sort((a, b) => (fitOf(b) ?? -1) - (fitOf(a) ?? -1))
  const needs = apps.filter(a => a.stage === 'needs_you')
  const row = (a, cls, sub) => (
    <button key={a.job_id} className="slat mini" onClick={() => onOpen(a.job_id)}>
      <i className={`sq ${cls}`} aria-hidden="true" /><span className="slat-t"><b>{a.company}</b><small>{sub}</small></span>
    </button>)
  return (
    <aside className="rail" aria-label="Queue and search">
      <section className="rail-box" data-rail="search">
        {s?.running
          ? <div className="rail-live"><span className="dot r" />{s.current || 'Searching'}<small>{s.percent}%, {s.new ?? 0} new</small></div>
          : <div className="rail-live idle"><span className="dot m" />No search running<Link className="link-btn" href="/">Run one</Link></div>}
      </section>
      <section className="rail-box" data-rail="queued">
        <h2>With the agent <em>{queued.length}</em></h2>
        {queued.length ? queued.slice(0, 5).map(a => row(a, 't-work', a.stage === 'preparing' ? 'being filled in' : 'waiting its turn'))
          : <p className="m">Queue a card and it lands here.</p>}
      </section>
      <section className="rail-box" data-rail="needs">
        <h2>Needs you <em>{needs.length}</em></h2>
        {needs.length ? needs.slice(0, 4).map(a => row(a, 't-call', reasonLabel(a.blocked_reason) || 'waiting for you'))
          : <p className="m">Nothing is stuck.</p>}
      </section>
    </aside>
  )
}

export default function TriageDeck({ rows, apps, done, secsLeft, owner, live = true, onDecide, onLater, onOpen }) {
  const dir = useRef(1)
  const top = rows[0]
  useEffect(() => { prefetch(rows.slice(1, 3).map(a => a.job_id)) }, [rows])
  const decide = kind => {
    if (!top) return
    dir.current = kind === 'skip' ? -1 : kind === 'later' ? 0 : 1
    if (kind === 'later') onLater(top.job_id)
    else onDecide(kind, top.job_id)
  }
  const total = done + rows.length
  const pct = total ? Math.round((done / total) * 100) : 0
  return (
    <div className="deck-wrap">
      <main className="deck-stage">
        <div className="deck-head">
          <span data-deck-left>{rows.length ? `${rows.length} to go` : 'Inbox zero'}{done ? `, ${done} decided` : ''}{secsLeft ? `, about ${secsLeft} min left at your pace` : ''}</span>
        </div>
        <div className="deck-track" aria-hidden="true"><motion.i initial={false} animate={{ width: `${pct}%` }} transition={{ duration: 0.4 }} /></div>
        <div className="deck" aria-live="polite">
          {rows[2] && <div className="deck-card ghost g2" aria-hidden="true" />}
          {rows[1] && <div className="deck-behind" aria-hidden="true" key={rows[1].job_id}><Card a={rows[1]} top={false} dir={dir} onDecide={() => {}} onOpen={() => {}} /></div>}
          <AnimatePresence initial={false}>
            {top && <Card key={top.job_id} a={top} top dir={dir} onDecide={decide} onOpen={onOpen} />}
          </AnimatePresence>
          {!top && (
            <div className="deck-empty">
              <b>Inbox zero.</b>
              <p>Every job has been queued or skipped. New ones land here as a search finds them.</p>
              <Link className="btn primary" href="/">Run a search from Today</Link>
            </div>)}
        </div>
        {top && (
          <div className="dock glass" role="toolbar" aria-label="Decide">
            <Key k="←" match={['ArrowLeft', 'x']} live={live} icon={Skip} onClick={() => decide('skip')} aria-label="Skip (left arrow or X)">Skip</Key>
            <Key k="↓" match={['ArrowDown', 'l']} live={live} icon={Later} onClick={() => decide('later')} aria-label="Later (down arrow or L)">Later</Key>
            <Key k="↑" match={['ArrowUp']} live={live} icon={FileText} onClick={() => onOpen(top.job_id)} aria-label="Details (up arrow or Enter)">Details</Key>
            <Key k="→" match={['ArrowRight', 'q']} live={live && owner} icon={Tray} tone="call" onClick={() => decide('queue')} disabled={!owner} title={owner ? '' : 'Only the owner account can queue applications.'}
                 aria-label="Queue (right arrow or Q)">Queue it</Key>
          </div>)}
      </main>

      <div className="next deck-next">
      <nav className="upnext" aria-label="Up next">
        <h2>Up next</h2>
        {rows.slice(1, 6).map(a => (
          <button key={a.job_id} className="slat" onClick={() => onOpen(a.job_id)}>
            <span className="b-fit">{fitOf(a) ?? '–'}</span><span className="slat-t"><b>{a.company}</b><small>{a.title}</small></span>
          </button>))}
        {rows.length <= 1 && <p className="m">That is the last one.</p>}
      </nav>
        <Rail apps={apps} onOpen={onOpen} />
      </div>
    </div>
  )
}
