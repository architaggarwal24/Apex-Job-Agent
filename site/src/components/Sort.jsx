'use client'
// Act one: a pile of new roles, each scored against the resume, then sorted by fit as you
// scroll. The cards are a list in ranked order (that is the page's resting state, and what
// you see with motion reduced); scrolling starts them scattered and unscored and walks
// each one home. Example data: the companies and the candidate are made up.
import { useEffect, useRef } from 'react'
import { lerp, motionOK, onMeasure, range, smooth, track } from '@/lib/scroll'

const MIN_FIT = 70
// title, company, fit, and where it starts in the pile (x, y as a share of the board, tilt)
const ROLES = [
  ['Senior Python Developer', 'Tesselate', 89, 0.62, 0.08, -7],
  ['Data Engineer', 'Hollow Oak', 58, 0.08, 0.30, 5],
  ['Full Stack Developer', 'Pinecrest', 94, 0.40, 0.62, 4],
  ['Platform Engineer', 'Halcyon Pay', 84, 0.90, 0.40, -4],
  ['QA Analyst', 'Saltmarsh', 41, 0.20, 0.86, 8],
  ['Site Reliability Engineer', 'Arclight', 93, 0.04, 0.02, 3],
  ['Backend Engineer', 'Brightwell', 91, 0.74, 0.74, -9],
  ['ML Engineer', 'Kestrel Health', 66, 0.52, 0.30, 6],
  ['Software Engineer II', 'Fernhill', 81, 0.96, 0.96, -3],
  ['Backend Engineer', 'Driftwood', 87, 0.30, 0.16, -5],
  ['Frontend Engineer', 'Oriel Labs', 73, 0.66, 0.50, 9],
  ['Support Engineer', 'Juniper Freight', 52, 0.48, 0.98, -6],
]
const RANKED = ROLES.map((r, i) => ({ t: r[0], c: r[1], s: r[2], fx: r[3], fy: r[4], rot: r[5], i }))
  .sort((a, b) => b.s - a.s)

export default function Sort() {
  const act = useRef(null)
  useEffect(() => {
    if (!motionOK()) return undefined
    const board = act.current.querySelector('.board')
    const cards = [...board.querySelectorAll('.card')]
    const scores = cards.map(c => c.querySelector('.card-s'))
    const state = act.current.querySelector('.board-state')
    let geo = []
    const offMeasure = onMeasure(() => {
      const bw = board.clientWidth, bh = board.clientHeight
      geo = cards.map((c, rank) => {
        const r = RANKED[rank]
        const cw = c.offsetWidth, ch = c.offsetHeight
        const tx = r.fx * (bw - cw) * 1.08 - (bw - cw) * 0.04, ty = r.fy * (bh - ch) * 1.1 - (bh - ch) * 0.05
        return { dx: tx - c.offsetLeft, dy: ty - c.offsetTop }
      })
    })
    let shown = cards.map(() => true), sorted = null
    const off = track(act.current, 'pin', p => {
      cards.forEach((c, rank) => {
        const r = RANKED[rank], g = geo[rank]
        if (!g) return
        const see = p > 0.06 + r.i * 0.028
        if (see !== shown[rank]) { shown[rank] = see; scores[rank].textContent = see ? String(r.s) : '–'; c.classList.toggle('scored', see) }
        const k = smooth(range(p, 0.42 + rank * 0.022, 0.72 + rank * 0.022))
        const u = 1 - k
        c.style.transform = `translate(${(g.dx * u).toFixed(1)}px, ${(g.dy * u).toFixed(1)}px) rotate(${(r.rot * u).toFixed(2)}deg) scale(${lerp(0.94, 1, k).toFixed(3)})`
        if (r.s < MIN_FIT) c.style.opacity = String(lerp(1, 0.4, k))
      })
      const now = p > 0.5
      if (now !== sorted) { sorted = now; state.textContent = now ? 'Sorted by fit' : '12 new roles' }
    })
    return () => { off(); offMeasure() }
  }, [])

  return (
    <section id="sort" ref={act} className="act act-sort" aria-labelledby="sort-h">
      <div className="stage grid12">
        <div className="say">
          <h2 id="sort-h">It finds the roles worth your time.</h2>
          <p>Apex reads the job boards you choose and scores every role against your resume, so the best fits wait at the top.</p>
          <p className="example">Example data</p>
        </div>
        <div className="sort-board">
          <p className="board-head"><span>Inbox</span><span className="board-state">Sorted by fit</span></p>
          <ol className="board" aria-label="Roles, sorted by fit">
            {RANKED.map(r => (
              <li key={r.i} className={`card scored${r.s < MIN_FIT ? ' low' : ''}`}>
                <span className="card-s">{r.s}</span>
                <span className="card-t">{r.t}</span>
                <span className="card-c">{r.c}{r.s < MIN_FIT ? `, below your minimum fit of ${MIN_FIT}` : ''}</span>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  )
}
