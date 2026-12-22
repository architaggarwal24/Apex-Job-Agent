// frontend/src/components/resume/Preview.jsx
//
// A resume as it will print: the HTML from POST /api/resume/preview in a sandboxed iframe
// (no scripts, no same-origin access - the content is data from an AI and from job pages),
// drawn at page width and scaled to fit the column.
'use client'
import { useEffect, useRef, useState } from 'react'

const PAGE_W = 820
const PAGE_H = 1160

export default function Preview({ html, label = 'Resume preview' }) {
  const box = useRef(null)
  const [scale, setScale] = useState(0.5)
  useEffect(() => {
    if (!box.current) return undefined
    const ro = new ResizeObserver(([e]) => setScale(Math.min(1, e.contentRect.width / PAGE_W)))
    ro.observe(box.current)
    return () => ro.disconnect()
  }, [])
  return (
    <div className="rs-paper" ref={box} style={{ height: PAGE_H * scale }}>
      {html
        ? <iframe title={label} sandbox="" srcDoc={html} style={{ width: PAGE_W, height: PAGE_H, transform: `scale(${scale})` }} />
        : <div className="rs-paper-empty m">The preview appears here.</div>}
    </div>
  )
}
