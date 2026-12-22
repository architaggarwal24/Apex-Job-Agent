// frontend/src/lib/agent.js
//
// What the agent is doing right now, for the live strip in the top bar and the badges
// beside the pages. One poller for the whole app (like lib/pipeline.js): every 4 s while an
// application is being filled, every 20 s otherwise; refreshAgent() polls at once (the
// Applications workspace calls it on every live event).
//   GET /api/applications?stage=preparing,needs_you,ready_for_review
//   GET /api/apply/status/{id}     the step the one being filled is on
//   GET /api/questions             how many questions wait for an answer
// Returns {working, step, calls, questions}: the application being filled (or null), which
// of LEGS it is on, how many applications wait for you, and how many questions there are to answer.
'use client'
import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { play } from '@/lib/sound'

const FAST = 4000
const SLOW = 20000
export const LEGS = ['Read the form', 'Fill it in', 'Check it', 'Submit']
const LEG_OF = { analyzing: 0, filling: 1, awaiting_input: 1, refilling: 1, screenshot_review: 2, submitting: 3, done: 3 }

let state = null
let timer = null
let users = 0
let asked = 0
let questions = 0
const listeners = new Set()

async function poll() {
  clearTimeout(timer)
  try {
    const rows = await api('/api/applications?stage=preparing,needs_you,ready_for_review&limit=500')
    const working = rows.find(a => a.stage === 'preparing') || null
    const waiting = rows.filter(a => a.stage !== 'preparing')
    let step = 0
    if (working) step = LEG_OF[(await api(`/api/apply/status/${working.job_id}`).catch(() => null))?.state] ?? 0
    const ids = new Set(waiting.map(a => a.job_id))
    if (state && [...ids].some(id => !state.ids.has(id))) play('call')
    const moved = !state || ids.size !== state.ids.size || [...ids].some(id => !state.ids.has(id))
    if (moved || Date.now() - asked > SLOW) {              // the Questions badge counts what that page will show
      asked = Date.now()
      questions = (await api('/api/questions').catch(() => null))?.items?.length ?? questions
    }
    state = { working, step, calls: waiting.length, questions, ids }
    listeners.forEach(fn => fn(state))
  } catch { /* keep the last state; the next poll tries again */ }
  if (users > 0) { clearTimeout(timer); timer = setTimeout(poll, state?.working ? FAST : SLOW) }
}

export function refreshAgent() { if (users > 0) poll() }

export function useAgent() {
  const [s, setS] = useState(state)
  useEffect(() => {
    listeners.add(setS)
    users += 1
    if (users === 1) poll()
    return () => { listeners.delete(setS); users -= 1; if (!users) clearTimeout(timer) }
  }, [])
  return s
}
