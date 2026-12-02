'use client'
// The name, drawn with the same rounded line as the mark, so one can turn into the other.
//
//   A = the mark's peak plus a crossbar. Scrolling down, P, E and X un-write themselves
//   (each line retracts the way a pen would lift it), the crossbar drops to become the
//   mark's base, the A moves to the centre and shrinks, the square fills in behind it, and
//   the mark fades out. At the bottom of the page the same thing runs backwards and the
//   name writes itself again above the download.
//
// <Thread> is the moving copy: fixed to the screen once the page knows motion is welcome
// (html.moving), sitting behind everything. Without JavaScript, or with reduced motion, it
// simply sits in the opening screen as a still wordmark.
import { useEffect, useRef } from 'react'
import { lerp, motionOK, onFrame, onMeasure, range, smooth, track } from '@/lib/scroll'

// Geometry, in a box 100 tall (the cap height). Stroke 19 for the word; the mark's own
// proportions (24-unit square, peak 11.5 tall, stroke 2.6) give 22.6 and a 208.7 square.
const A_CX = 61, A_CY = 50
const BOX = { x: -10, y: -10, w: 464, h: 120 }
const WORD_STROKE = 19, MARK_STROKE = 22.6
const SQUARE = 208.7, SQUARE_DY = 2.2, SQUARE_R = 56
const LETTERS = [                                   // the order a hand would write them
  ['p', 'M156 100 V0 H184 A28 28 0 0 1 184 56 H156'],
  ['e', 'M314 0 H252 V100 H314 M252 50 H302'],
  ['x', 'M354 0 L444 100 M444 0 L354 100'],
]
const BAR = (k) => `M${lerp(23.2, 30.5, k)} ${lerp(62, 100, k)} H${lerp(98.8, 91.5, k)}`

export function WordmarkSVG({ className, svgRef }) {
  return (
    <svg ref={svgRef} className={className} viewBox={`${BOX.x} ${BOX.y} ${BOX.w} ${BOX.h}`} aria-hidden="true" focusable="false"
         fill="none" strokeLinecap="round" strokeLinejoin="round">
      <g data-all="">
        <rect data-square="" x={A_CX - SQUARE / 2} y={A_CY + SQUARE_DY - SQUARE / 2} width={SQUARE} height={SQUARE} rx={SQUARE_R} />
        <g data-a="" strokeWidth={WORD_STROKE}>
          <path data-draw="" pathLength="1" d="M0 100 L61 0 L122 100" />
          <path data-draw="" data-bar="" pathLength="1" d={BAR(0)} />
        </g>
        {LETTERS.map(([k, d]) => <path key={k} data-draw="" data-letter={k} pathLength="1" strokeWidth={WORD_STROKE} d={d} />)}
      </g>
    </svg>
  )
}

// state(svg, t, size): t = 0 is the word, 1 is the finished mark. `size` is the mark's
// target size on screen in px; `intro` (0..1) is the first-load writing of the word.
function paint(parts, t, markPx, intro = 1) {
  const { all, square, a, bar, letters, draws, wordPx } = parts
  // first load: every line writes itself in turn
  draws.forEach((el, i) => {
    const w = smooth(range(intro, i * 0.13, i * 0.13 + 0.42))
    el.style.strokeDashoffset = String(1 - w)
  })
  if (intro < 1 && t === 0) return
  // P, E, X un-write, last letter first
  letters.forEach((el, i) => {
    const s = 0.16 * (letters.length - 1 - i)
    const u = smooth(range(t, s, s + 0.34))
    el.style.strokeDashoffset = String(u)
    el.style.opacity = String(1 - range(u, 0.85, 1))
  })
  const k = smooth(range(t, 0.3, 0.68))
  bar.setAttribute('d', BAR(k))
  a.setAttribute('stroke-width', String(lerp(WORD_STROKE, MARK_STROKE, smooth(range(t, 0.4, 0.8)))))
  const g = smooth(range(t, 0.36, 0.9))
  const target = wordPx > 0 ? markPx / (SQUARE * (wordPx / BOX.w)) : 0.4
  const s = lerp(1, target, g)
  const dx = lerp(0, BOX.x + BOX.w / 2 - A_CX, g)
  all.setAttribute('transform', `translate(${dx} 0) translate(${A_CX} ${A_CY}) scale(${s}) translate(${-A_CX} ${-A_CY})`)
  const q = smooth(range(t, 0.74, 1))
  square.style.opacity = String(q)
  a.style.stroke = q > 0 ? `color-mix(in srgb, var(--ink) ${Math.round((1 - q) * 100)}%, var(--bg))` : ''
}

export default function Thread() {
  const ref = useRef(null)
  useEffect(() => {
    if (!motionOK()) return undefined
    const svg = ref.current
    const letters = [...svg.querySelectorAll('[data-letter]')]
    const parts = {
      all: svg.querySelector('[data-all]'), square: svg.querySelector('[data-square]'), a: svg.querySelector('[data-a]'),
      bar: svg.querySelector('[data-bar]'), letters,
      draws: [...svg.querySelectorAll('[data-a] [data-draw]'), ...letters],   // the A's peak, its bar, then P, E, X
      wordPx: 0,
    }
    let markPx = 160
    const offMeasure = onMeasure(() => {
      parts.wordPx = svg.getBoundingClientRect().width
      markPx = Math.min(window.innerWidth * 0.3, window.innerHeight * 0.3, 240)
    })

    let close = 0
    const closeEl = document.getElementById('close')
    const offClose = closeEl ? track(closeEl, 'pin', (p, y, h, raw) => { close = raw }) : () => {}

    // The first-load writing, only when the page opens at the top.
    let intro = window.scrollY < 10 ? 0 : 1
    let introRaf = 0
    const t0 = performance.now()
    const DUR = 1900
    const tick = now => {
      intro = Math.min(1, (now - t0) / DUR)
      if (window.scrollY > 10) intro = 1
      draw()
      if (intro < 1) introRaf = requestAnimationFrame(tick)
    }
    const root = svg.closest('.thread')
    root.classList.add('ready')
    // the line and the button step back as soon as you scroll, so the mark forms on a clear stage
    const say = root.parentElement?.querySelector('.opening-say')
    let sayOp = -1
    let last = ''
    const draw = () => {
      const y = window.scrollY, vh = window.innerHeight
      let t, op
      if (close > -0.3) {
        // the mark fades up while the last screen slides in, then writes the name once it holds
        t = 1 - smooth(range(close, 0.02, 0.5))
        op = smooth(range(close, -0.3, -0.04))
      } else {
        // the name becomes the mark by two thirds of a screen, then the mark fades before act one holds
        const H = vh * 0.62
        t = smooth(range(y, 0, H))
        op = 1 - smooth(range(y, H * 0.92, H + vh * 0.3))
      }
      const so = Math.round((1 - smooth(range(y, vh * 0.04, vh * 0.3))) * 100) / 100
      if (say && so !== sayOp) { sayOp = so; say.style.opacity = String(so); say.style.visibility = so <= 0 ? 'hidden' : '' }
      const key = `${t.toFixed(4)}|${op.toFixed(3)}|${intro.toFixed(3)}|${markPx}|${parts.wordPx}`
      if (key === last) return
      last = key
      root.style.opacity = String(op)
      root.style.visibility = op <= 0.001 ? 'hidden' : 'visible'
      paint(parts, t, markPx, intro)
    }
    const offFrame = onFrame(draw)
    if (intro < 1) { root.classList.add('writing'); introRaf = requestAnimationFrame(tick) } else draw()
    const done = setTimeout(() => root.classList.remove('writing'), DUR)
    return () => { offFrame(); offClose(); offMeasure(); cancelAnimationFrame(introRaf); clearTimeout(done) }
  }, [])

  return (
    <div className="thread" aria-hidden="true">
      <WordmarkSVG className="word" svgRef={ref} />
    </div>
  )
}
