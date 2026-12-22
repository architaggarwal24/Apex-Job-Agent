// frontend/src/app/insights/page.jsx
//
// Insights: how your applications turned out (GET /api/analytics/outcomes - db/outcomes_db.py).
//   * the overall numbers as one strip at the top;
//   * reply / interview / offer rates by source, title, score band or resume variant (one at a
//     time, picked above the table), as plain CSS bars (no chart library). A group below the
//     sample-size threshold shows "not enough data" - never a number, never a bar;
//   * the calibration: each score band's reply rate against the overall rate, and the
//     recommended auto_skip_score_threshold with its reason. "Apply this threshold" saves it
//     (POST /api/settings - owner only; disabled for other accounts);
//   * where the sent applications went, from job site to result (components/insights/Flow.jsx);
//   * the pipeline charts (funnel, sources, score distribution) below;
//   * AI use: calls and an estimated cost over the last 7 or 30 days, by what the AI did
//     (GET /api/usage - core/usage.py).
'use client'
import { useCallback, useEffect, useState } from 'react'
import { api, send } from '@/lib/api'
import { DIMENSIONS, RATES, medianView, rateView } from '@/lib/insights'
import { OWNER_ONLY, useMe } from '@/lib/me'
import { motion } from 'motion/react'
import { EASE } from '@/lib/motion'
import Analytics from '@/components/applications/Analytics'
import Flow from '@/components/insights/Flow'
import Toast from '@/components/ui/Toast'
import { sourceName } from '@/lib/stages'
import { SkeletonCard, SkeletonRows } from '@/components/layout/Skeleton'

const COUNT = { reply_rate: 'replies', interview_rate: 'interviews', offer_rate: 'offers' }
const Bar = ({ pct }) => <motion.i initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.6, ease: EASE }} style={{ width: `${pct}%` }} />

function Rate({ value, label, title }) {
  const r = rateView(value)
  return (
    <div className="ib-rate" role="cell" title={title}>
      <span className="ib-lbl">{label}</span>
      {r.pct === null ? <span className="ib-nodata">{r.text}</span>
        : <><span className="ib-bar"><Bar pct={r.pct} /></span><span className="ib-n">{r.text}</span></>}
    </div>
  )
}

// One outcome group as a row: counts, then each rate as a mini bar. A group below the
// sample-size threshold gets the warning across the rate columns - no number, no bar.
function Group({ g, min, by }) {
  const small = g.outcomes < min
  return (
    <div className={`ib-row ib-group ${small ? 'small' : ''}`} data-group={g.key} role="row">
      <b className="ib-key" role="cell">{by === 'source' ? sourceName(g.key) : g.key}</b>
      <span className="ib-sent num" role="cell">{g.outcomes}</span>
      {small ? <div className="ib-warn" role="cell">{min - g.outcomes} more needed before it has rates</div>
        : <>{RATES.map(([k, l]) => <Rate key={k} label={l} value={g[k]} title={`${g[COUNT[k]]} of ${g.outcomes} submitted`} />)}
            <span className="ib-med m" role="cell"><span className="ib-lbl">First response</span>{medianView(g.median_days_to_first_response)}</span></>}
    </div>
  )
}

// The overall numbers as a strip. Rates the server holds back stay "not enough data".
function Overall({ g, min }) {
  const small = g.outcomes < min
  const cell = (label, value, key) => (
    <div className={`tl ${value === '–' ? 'none' : ''}`} data-overall={key}><b>{value}</b><span>{label}</span></div>)
  return (
    <div className="tally ib-overall" data-group={g.key}>
      {cell('Sent', g.outcomes, 'outcomes')}
      {RATES.map(([k, l]) => { const r = rateView(g[k]); return cell(`${l} rate`, small || r.pct === null ? '–' : r.text, k) })}
      {cell('First response, median', small || g.median_days_to_first_response == null ? '–' : medianView(g.median_days_to_first_response), 'median')}
    </div>
  )
}

function Calibration({ cal, owner, onApplied, flash }) {
  const [busy, setBusy] = useState(false)
  if (cal.status !== 'ok') return (
    <p className="calm" data-calibration="not-enough">{cal.reason}</p>
  )
  const rec = cal.recommended_auto_skip_score_threshold
  const apply = async () => {
    if (!confirm(`Set the auto-skip score threshold to ${rec}? Jobs scoring below it will be skipped.`)) return
    setBusy(true)
    try { await send('/api/settings', 'POST', { auto_skip_score_threshold: String(rec) }); flash(true, `Auto-skip threshold set to ${rec}`); onApplied() }
    catch (e) { flash(false, e.message) }
    setBusy(false)
  }
  return (
    <div data-calibration="ok">
      <p className="ib-reason">{cal.reason}</p>
      <div className="row" style={{ marginBottom: 'var(--sp2)' }}>
        <span className="m">Current threshold</span><b data-current-threshold>{cal.current_threshold}</b>
        <span className="m">Recommended</span><b data-recommended>{rec}</b>
        <span className="spacer" />
        <button className="btn primary" disabled={!owner || busy || rec === cal.current_threshold}
                title={!owner ? OWNER_ONLY : rec === cal.current_threshold ? 'Already in use' : ''} onClick={apply}>Apply this threshold</button>
      </div>
      {!owner && <div className="hint">{OWNER_ONLY}</div>}
      <div className="m" style={{ marginBottom: '.5rem' }}>Reply rate by score band (the line is the overall rate, {cal.overall_reply_rate}%)</div>
      {cal.bands.map(b => {
        const r = rateView(b.reply_rate)
        return (
          <div key={b.band} className="ib-rate" data-band={b.band}>
            <span className="ib-lbl">{b.band}</span>
            {r.pct === null ? <span className="ib-nodata">not enough data ({b.outcomes})</span> : <>
              <span className={`ib-bar ${b.underperforms ? 'bad' : ''}`}><Bar pct={r.pct} />
                <em style={{ left: `${Math.min(100, cal.overall_reply_rate)}%` }} title={`overall ${cal.overall_reply_rate}%`} /></span>
              <span className="ib-n">{r.text}</span></>}
          </div>)
      })}
    </div>
  )
}

export default function Insights() {
  const me = useMe()
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState(null)
  const [by, setBy] = useState(DIMENSIONS[0][0])
  const flash = (ok, text) => setMsg({ ok, text })
  const load = useCallback(() => api('/api/analytics/outcomes').then(x => { setD(x); setErr('') }).catch(e => setErr(e.message)), [])
  useEffect(() => { load() }, [load])
  useEffect(() => { if (!msg) return undefined; const t = setTimeout(() => setMsg(null), 6000); return () => clearTimeout(t) }, [msg])
  const label = (DIMENSIONS.find(([k]) => k === by) || [])[1] || ''

  return (
    <>
      <div className="page-head"><div>
        <h1>Insights</h1>
        <p className="sub">{d ? `${d.outcomes} application${d.outcomes === 1 ? '' : 's'} sent so far. A rate shows up once its group has ${d.min_group}, so a lucky few never look like a trend.` : 'Loading…'}</p>
      </div></div>
      <Toast msg={msg} />
      {err && <div className="blank"><b>The numbers did not load.</b><p>{err} <button className="link-btn" onClick={load}>Try again</button></p></div>}
      {!d && !err && <><SkeletonRows n={1} label="Loading insights" /><SkeletonCard lines={5} label="Loading outcomes" /></>}
      {d && <>
        <Overall g={d.overall} min={d.min_group} />
        <section className="sec"><h2>Where they went</h2><Flow /></section>
        <div className="cols">
          <section className="sec ib-break" data-dimension={by}>
            <div className="ib-break-head">
              <h2>Outcomes by {label.toLowerCase()}</h2>
              <div className="pills" role="tablist" aria-label="Group outcomes by">
                {DIMENSIONS.map(([k, l]) => (
                  <button key={k} role="tab" aria-selected={by === k} className={`pill ${by === k ? 'on' : ''}`} onClick={() => setBy(k)} data-by={k}>{l}</button>))}
              </div>
            </div>
            {d.by[by].length ? (
              <div className="ib-table" role="table" aria-label={`Outcomes by ${label.toLowerCase()}`}>
                <div className="ib-row ib-th" role="row">
                  <span role="columnheader">{label}</span><span role="columnheader">Sent</span>
                  {RATES.map(([k, l]) => <span key={k} role="columnheader">{l}</span>)}<span role="columnheader">First response</span>
                </div>
                {d.by[by].map(g => <Group key={g.key} g={g} min={d.min_group} by={by} />)}
              </div>)
              : <p className="calm">Nothing has been sent yet.</p>}
          </section>
          <section className="sec ib-cal">
            <h2>Which scores to skip</h2>
            <Calibration cal={d.calibration} owner={!!me?.owner} onApplied={load} flash={flash} />
          </section>
        </div>
      </>}
      <Analytics version={0} />
      <AiUse />
    </>
  )
}

// After the page: the outcome tests read the page's first tablist as the dimension switch.
const money = v => (v === 0 ? '$0' : v < 0.01 ? 'under $0.01' : `$${v.toFixed(v < 10 ? 2 : 0)}`)

function AiUse() {
  const [days, setDays] = useState(7)
  const [u, setU] = useState(null)
  useEffect(() => { api(`/api/usage?days=${days}`).then(setU).catch(() => setU(false)) }, [days])
  const top = u ? Math.max(0.0001, ...u.by_purpose.map(p => p.cost_usd)) : 1
  return (
    <section className="sec ai-use" data-ai-use>
      <div className="ib-break-head">
        <h2>AI use</h2>
        <div className="pills" role="tablist" aria-label="Period">
          {[7, 30].map(n => <button key={n} role="tab" aria-selected={days === n} className={`pill ${days === n ? 'on' : ''}`} onClick={() => setDays(n)}>{n} days</button>)}
        </div>
      </div>
      {u === null && <SkeletonRows n={2} label="Loading AI use" />}
      {u === false && <div className="m">Couldn't read the AI meter.</div>}
      {u && (u.calls === 0
        ? <p className="calm">No AI calls in the last {days} days.</p>
        : <>
            <p className="ai-total"><b>{money(u.cost_usd)}</b> <span className="m">{u.estimated ? 'estimated, ' : ''}for {u.calls.toLocaleString()} AI call{u.calls === 1 ? '' : 's'} ({(u.prompt_tokens + u.completion_tokens).toLocaleString()} tokens)</span></p>
            <div className="ai-rows" role="table" aria-label="AI use by purpose">
              {u.by_purpose.map(p => (
                <div key={p.key} className="ai-row" role="row">
                  <span role="cell">{p.key}</span>
                  <span className="ai-bar" aria-hidden="true"><Bar pct={Math.round(p.cost_usd / top * 100)} /></span>
                  <span role="cell" className="m">{p.calls.toLocaleString()} calls</span>
                  <span role="cell">{money(p.cost_usd)}</span>
                </div>))}
            </div>
            <div className="hint">Prices are list prices per model{u.estimated ? '; a model Apex has no price for is counted at a mid-range rate' : ''}. Your provider's bill is the real number. Models running on your own computer cost nothing.</div>
          </>)}
    </section>
  )
}
