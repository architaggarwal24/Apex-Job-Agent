'use client'
// The storm becomes the board: roles land in the order they were found, each fit score turns
// over, then the rows change places until the best is on top. The board never sits still:
// labels keep turning and new roles keep passing along its foot. Without motion it is the
// finished, sorted board. Example data: the companies are made up.
import { useEffect, useRef } from 'react'
import Flap, { flapTo } from '@/film/Flap'
import { lerp, motionOK, out, paused, range, scene, smooth, tick } from '@/film/film'

const MIN_FIT = 70
const ROLES = [
  ['Data Engineer', 'Hollow Oak', 58], ['Platform Engineer', 'Halcyon Pay', 84], ['Backend Engineer', 'Brightwell', 91],
  ['QA Analyst', 'Saltmarsh', 41], ['Full Stack Developer', 'Pinecrest', 94], ['ML Engineer', 'Kestrel Health', 66],
  ['Site Reliability Engineer', 'Arclight', 88], ['Frontend Engineer', 'Oriel Labs', 73],
].map(([t, c, s], i) => ({ t, c, s, i }))
const RANKED = [...ROLES].sort((a, b) => b.s - a.s)
const PASSING = ['Support Engineer at Juniper Freight', 'Software Engineer II at Fernhill', 'Python Developer at Tesselate', 'DevOps Engineer at Marrow', 'Backend Engineer at Driftwood', 'Data Analyst at Quillon', 'Cloud Engineer at Northmere']
const label = r => (r.s < MIN_FIT ? 'Low fit' : 'Good fit')

export default function Sort() {
  const act = useRef(null)
  useEffect(() => {
    if (!motionOK()) return undefined
    const root = act.current, board = root.querySelector('.fb'), say = root.querySelector('.say'), rows = [...root.querySelectorAll('.fb-row')], head = root.querySelector('.fb-state')
    const parts = rows.map(r => ({ fit: r.querySelector('.fit'), tag: r.querySelector('.tag') }))
    const last = rows.map(() => ''); let p0 = 0
    const off = scene(root, (p, raw) => {
      p0 = p
      const rh = rows[0].offsetHeight
      const inn = smooth((raw + 0.22) / 0.3), gone = smooth((p - 0.9) / 0.1)
      board.style.transform = `translate3d(0, ${(lerp(40, 0, inn) - gone * 6).toFixed(1)}svh, ${lerp(-520, 0, inn).toFixed(0)}px) rotateX(${lerp(58, 0, inn).toFixed(2)}deg) scale(${1 + gone * 0.7})`
      board.style.opacity = String(Math.min(inn * 1.6, 1) * (1 - gone))
      say.style.clipPath = `inset(-10% ${(100 - 110 * out((raw + 0.04) / 0.16)).toFixed(1)}% -10% -10%)`
      say.style.opacity = String(1 - gone); say.dataset.on = String(range(raw, -0.05, 0.05) * (1 - gone)); board.dataset.on = String(inn * (1 - gone))
      rows.forEach((el, rank) => {
        const r = RANKED[rank]
        const k = smooth((p - 0.44 - rank * 0.018) / 0.24), fly = Math.sin(k * Math.PI)
        const y = (r.i - rank) * rh * (1 - k)
        el.style.transform = `translate3d(${(fly * (r.i > rank ? -14 : 14)).toFixed(1)}px, ${y.toFixed(1)}px, ${(fly * 70).toFixed(0)}px)`
        el.style.zIndex = fly > 0.05 ? String(20 - rank) : ''
        const stage = p < 0.1 + r.i * 0.036 ? 'new' : k < 0.96 ? 'fit' : 'done'
        if (stage !== last[rank]) {
          last[rank] = stage
          flapTo(parts[rank].fit, stage === 'new' ? '  ' : String(r.s)); flapTo(parts[rank].tag, stage === 'new' ? 'Found' : stage === 'fit' ? 'Scored' : label(r))
          el.dataset.stage = stage === 'done' ? label(r).split(' ')[0].toLowerCase() : stage
        }
      })
      flapTo(head, p > 0.5 ? 'Best fit first' : p > 0.12 ? 'Scoring' : 'New roles')
    })
    // something on the board is always turning over
    let wait = 0, n = 0
    const offTick = tick(d => { wait -= d; if (wait > 0 || paused() || p0 <= 0 || p0 >= 1) return; wait = 0.55; const el = parts[(n++ * 5) % rows.length].tag, t = el.dataset.text; el.dataset.text = ''; flapTo(el, t, { spins: 2 }); el.querySelectorAll('i').forEach((c, i) => c.animate?.([{ transform: 'rotateX(0)' }, { transform: 'rotateX(-92deg)', offset: 0.5 }, { transform: 'rotateX(0)' }], { duration: 260, delay: i * 30 })) })
    return () => { off(); offTick() }
  }, [])
  return (
    <section id="sort" ref={act} data-s="1" className="act act-sort" aria-labelledby="sort-h">
      <div className="stage"><div className="wrap split">
        <div className="say" data-clear="1">
          <h2 id="sort-h">It finds the roles worth your time.</h2>
          <p>Apex reads the job boards you choose and scores every role against your resume, so the best fits wait at the top.</p>
        </div>
        <div className="fb" data-clear=".9">
          <div className="fb-head"><Flap className="fb-state" text="Best fit first" len={14} /><span className="mut">Example data</span></div>
          <ol aria-label="Roles, best fit first">
            {RANKED.map(r => (
              <li key={r.i} className="fb-row" data-stage={label(r).split(' ')[0].toLowerCase()}>
                <Flap className="fit" text={String(r.s)} len={2} />
                <span className="fb-t"><b>{r.t}</b><span className="mut">{r.c}</span></span>
                <span className="fb-tag"><b className="sq" /><Flap className="tag" text={label(r)} len={8} /></span>
              </li>))}
          </ol>
          <div className="fb-foot" aria-hidden="true"><div className="run">{[0, 1].map(k => <span key={k}>{PASSING.map(t => <span key={t}>{t}</span>)}</span>)}</div></div>
        </div>
      </div></div>
    </section>
  )
}
