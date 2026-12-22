// frontend/src/components/applications/Analytics.jsx
//
// The old Pipeline page's charts: conversion funnel, applications by source and the
// How they scored (GET /api/tracking/analytics).
'use client'
import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { sourceName } from '@/lib/stages'
import { SkeletonRows } from '@/components/layout/Skeleton'

function Bars({ rows, label, value }) {
  const max = Math.max(1, ...rows.map(value))
  if (!rows.length) return <div className="m">Nothing yet</div>
  return rows.map((r, i) => (
    <div className="an-row" key={i}>
      <span className="an-lbl">{label(r)}</span>
      <span className="an-bar"><i style={{ transform: `scaleX(${value(r) / max})` }} /></span>
      <span className="an-n">{value(r)}</span>
    </div>))
}

export default function Analytics({ version }) {
  const [d, setD] = useState(null)
  const [open, setOpen] = useState(true)
  useEffect(() => { if (open) api('/api/tracking/analytics').then(setD).catch(() => setD(null)) }, [open, version])
  return (
    <details className="sec an" open={open} onToggle={e => setOpen(e.currentTarget.open)}>
      <summary><h2>Every application so far</h2></summary>
      {open && !d && <SkeletonRows n={4} label="Loading analytics" />}
      {d && <div className="an-grid">
        <div><div className="an-title">How far they got</div><Bars rows={d.funnel} label={r => r.stage} value={r => r.count} /></div>
        <div><div className="an-title">Where they came from</div><Bars rows={d.sources} label={r => sourceName(r.source)} value={r => r.n} /></div>
        <div><div className="an-title">How they scored</div><Bars rows={d.score_dist} label={r => r.range} value={r => r.count} /></div>
      </div>}
    </details>
  )
}
