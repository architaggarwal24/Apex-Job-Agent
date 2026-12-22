'use client'
// The one still moment. Every slip hangs in the air, every label holds, and the lamp under the
// peak turns out to be a button: the Approve key, standing where the light was. Pressing it
// starts the world again. Scrolling on does too, so nobody is trapped. This page sends nothing.
import { useEffect, useRef, useState } from 'react'
import { approve, clamp01, lamp, motionOK, out, scene, size, smooth, unapprove } from '@/film/film'

const SAID = {
  approve: 'In Apex, this is the moment it sends. This page sent nothing.',
  edit: 'In Apex, Edit opens the marked answer so you can change it before anything is sent.',
  skip: 'In Apex, Skip puts the role away and nothing is sent.',
}

export default function Stop() {
  const act = useRef(null)
  const [did, setDid] = useState(null)
  useEffect(() => {
    if (!motionOK()) return undefined
    const root = act.current, say = root.querySelector('.stop-say'), key = root.querySelector('.lamp-key'), more = root.querySelector('.stop-more')
    const off = scene(root, (p, raw) => {
      const inn = out((raw + 0.06) / 0.14), gone = smooth((raw - 1.02) / 0.25)
      say.style.opacity = String(clamp01(inn) * (1 - gone)); say.style.transform = `scale(${(1.14 - inn * 0.14).toFixed(3)})`; say.dataset.on = say.style.opacity
      const at = lamp(), { vw, vh } = size(), k = out((raw + 0.02) / 0.16), rest = 0.6
      const x = at ? at.x : 0.5, y = at ? Math.min(0.72, Math.max(0.5, at.y)) : rest
      key.style.left = `${(x * 100).toFixed(2)}%`; key.style.top = `${(y * 100).toFixed(2)}%`
      key.style.transform = `translate(-50%, -50%) scale(${(0.05 + 0.95 * k).toFixed(3)})`; key.style.opacity = String(clamp01(k * 4) * (1 - gone)); key.style.pointerEvents = k < 0.3 || gone > 0.5 ? 'none' : ''
      more.style.opacity = String(smooth((raw - 0.08) / 0.12) * (1 - gone)); more.dataset.on = more.style.opacity
      more.style.top = `${(y * vh + (vw < 700 ? 74 : 92)).toFixed(0)}px`; more.style.pointerEvents = more.style.opacity < 0.3 ? 'none' : ''
    })
    return () => { off(); unapprove() }
  }, [])
  const press = () => { setDid('approve'); approve() }
  const again = () => { setDid(null); unapprove() }
  return (
    <section id="stop" ref={act} data-s="3" className="act act-stop" aria-labelledby="stop-h">
      <div className="stage">
        <div className="stop-say" data-clear=".9">
          <h2 id="stop-h">{did === 'approve' ? 'And it moves again.' : 'Then everything stops.'}</h2>
          <p>Nothing is sent until you press Approve. <span className="nb">Auto-submit</span> stays off unless you turn it on.</p>
        </div>
        <button type="button" className={`lamp-key${did === 'approve' ? ' done' : ''}`} aria-pressed={did === 'approve'} onClick={press}>
          <span>{did === 'approve' ? 'Approved' : 'Approve'}</span><small>Backend Engineer, Brightwell</small></button>
        <div className="stop-more">
          <p className="stop-said" role="status">{did ? SAID[did] : '8 fields filled, 1 marked for you to check.'}</p>
          <div className="row">
            {did === 'approve' ? <button type="button" className="btn" onClick={again}>Stop it again</button> : <>
              <button type="button" className="btn" onClick={() => setDid('edit')}>Edit</button>
              <button type="button" className="btn" onClick={() => setDid('skip')}>Skip</button></>}
          </div>
        </div>
      </div>
    </section>
  )
}
