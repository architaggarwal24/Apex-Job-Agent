// frontend/src/components/ui/Flap.jsx
//
// A stage label on the board. When the stage really changes, its letters turn over one
// after another, like a departures board; at first sight, and with motion reduced, it is
// just there. Screen readers get the word, never the letters.
'use client'
import { useEffect, useRef, useState } from 'react'

// What each label last said, by `id`: a row that moves to another group is built again
// there, and its label still has to know that the word changed.
const said = new Map()

export default function Flap({ children, id, tone = 'off', live = false }) {
  const text = String(children)
  const was = useRef(id ? said.get(id) ?? text : text)
  const [turn, setTurn] = useState(0)
  useEffect(() => {
    if (id) said.set(id, text)
    if (was.current !== text) { was.current = text; setTurn(t => t + 1) }
  }, [id, text])
  return (
    <span className={`flap t-${tone} ${live ? 'live' : ''}`} aria-label={text}>
      <i className="sq" aria-hidden="true" />
      <span aria-hidden="true" key={turn} className={turn ? 'turn' : ''}>
        {turn ? [...text].map((c, i) => <b key={i} style={{ '--i': i }}>{c === ' ' ? '\u00a0' : c}</b>) : text}</span>
    </span>
  )
}
