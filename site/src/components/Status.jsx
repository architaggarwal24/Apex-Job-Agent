'use client'
// What the agent in the film is doing right now, as the app's own flap label.
import { useEffect, useRef } from 'react'
import Flap, { flapTo } from '@/film/Flap'
import { motionOK, onState } from '@/film/film'

const LONGEST = 'Waiting for you'
export default function Status() {
  const ref = useRef(null)
  useEffect(() => {
    if (!motionOK()) return undefined
    return onState(s => { const box = ref.current; if (!box) return; box.dataset.state = s; flapTo(box.querySelector('.flap'), s) })
  }, [])
  return <div className="status" ref={ref} data-state="Searching" aria-hidden="true"><b className="sq" /><Flap text="Searching" len={LONGEST.length} say={false} /></div>
}
