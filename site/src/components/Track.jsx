'use client'
// After yes: every application as a line of light from the site it went to, to how it ended.
// Dots keep travelling for as long as you watch. It is the app's Insights chart, set moving.
// Example data. Drawn on one canvas; a screen reader gets the same numbers as a sentence.
import { useEffect, useRef } from 'react'
import { lerp, motionOK, scene, smooth, tick } from '@/film/film'

const SITES = ['Greenhouse', 'Ashby', 'Lever', 'LinkedIn', 'Naukri', 'Indeed']
const ENDS = [['Offer', '--ok'], ['In talks', '--talk'], ['No reply yet', '--accent'], ['They said no', '--faint']]
const LINKS = [[0, 0, 1], [0, 1, 2], [0, 2, 1], [1, 1, 2], [1, 2, 1], [2, 2, 1], [2, 3, 2], [3, 2, 2], [3, 3, 1], [4, 2, 1], [4, 3, 2], [5, 2, 1]]
const TOTAL = LINKS.reduce((n, l) => n + l[2], 0)
const sum = (k, i) => LINKS.reduce((n, l) => n + (l[k] === i ? l[2] : 0), 0)

export default function Track() {
  const act = useRef(null)
  useEffect(() => {
    const root = act.current, cv = root.querySelector('canvas'), c = cv.getContext('2d'), say = root.querySelector('.say')
    let W = 0, H = 0, bands = [], left = [], right = [], ink = {}, grow = 1, seen = true
    const read = () => { const s = getComputedStyle(document.documentElement); ink = { txt: s.getPropertyValue('--ink').trim(), mut: s.getPropertyValue('--muted').trim(), ends: ENDS.map(e => s.getPropertyValue(e[1]).trim()) } }
    const lay = () => {
      const d = Math.min(devicePixelRatio || 1, 2); W = cv.clientWidth; H = cv.clientHeight; cv.width = W * d; cv.height = H * d; c.setTransform(d, 0, 0, d, 0, 0)
      const small = W < 620, x0 = small ? 92 : 150, x1 = W - (small ? 122 : 170), gl = H * 0.055, gr = H * 0.09
      const unitL = (H - gl * (SITES.length - 1)) / TOTAL, unitR = (H - gr * (ENDS.length - 1)) / TOTAL, u = Math.min(unitL, unitR)
      const col = (n, g, k) => { const tot = TOTAL * u + g * (n - 1); let y = (H - tot) / 2; return Array.from({ length: n }, (_, i) => { const h = sum(k, i) * u, o = { y, h, at: y }; y += h + g; return o }) }
      left = col(SITES.length, gl, 0); right = col(ENDS.length, gr, 1)
      bands = LINKS.map(([a, b, n]) => { const h = n * u, o = { a, b, n, h, x0, x1, y0: left[a].at + h / 2, y1: right[b].at + h / 2 }; left[a].at += h; right[b].at += h; return o })
      left.forEach(o => { o.x = x0 }); right.forEach(o => { o.x = x1 })
    }
    const at = (b, t) => { const m = 1 - t, xm = (b.x0 + b.x1) / 2; return [m * m * m * b.x0 + 3 * m * m * t * xm + 3 * m * t * t * xm + t * t * t * b.x1, m * m * m * b.y0 + 3 * m * m * t * b.y0 + 3 * m * t * t * b.y1 + t * t * t * b.y1] }
    const draw = time => {
      c.clearRect(0, 0, W, H); c.lineCap = 'butt'
      bands.forEach((b, i) => {
        const k = smooth(grow * 1.8 - i * 0.065); if (k <= 0) return
        c.globalAlpha = 0.34; c.strokeStyle = ink.ends[b.b]; c.lineWidth = b.h; c.beginPath(); c.moveTo(b.x0, b.y0)
        const steps = 26; for (let j = 1; j <= steps * k; j++) c.lineTo(...at(b, j / steps)); c.stroke()
        c.globalAlpha = 1; c.fillStyle = ink.ends[b.b]
        for (let j = 0; j < b.n * 12; j++) {
          const t = (j / (b.n * 12) + ((j * 0.618 + i * 0.37) % 1) * 0.12 + time * (0.055 + ((j * 7) % 5) * 0.006) + i * 0.13) % 1; if (t > k) continue
          const [x, y] = at(b, t), off = (((j * 7.31 + i * 0.7) % 1) - 0.5) * Math.max(0, b.h - 6), r = 1.8 + ((j * 13) % 5) * 0.55
          c.globalAlpha = Math.min(1, t * 9, (1 - t) * 12); c.beginPath(); c.arc(x, y + off, r, 0, 6.3); c.fill()
        }
      })
      const small = W < 620, f = small ? 13 : 16; c.textBaseline = 'middle'; c.font = `500 ${f}px Ronzino, sans-serif`
      const kl = smooth(grow * 3), kr = smooth(grow * 2.4 - 1.1)
      c.globalAlpha = kl; c.fillStyle = ink.txt; c.textAlign = 'right'
      left.forEach((o, i) => { c.fillRect(o.x - 5, o.y, 5, o.h); c.fillText(SITES[i], o.x - 16, o.y + o.h / 2) })
      c.globalAlpha = kr; c.textAlign = 'left'
      right.forEach((o, i) => { c.fillStyle = ink.ends[i]; c.fillRect(o.x, o.y, 5, o.h); c.fillStyle = ink.txt; c.fillText(ENDS[i][0], o.x + 16, o.y + o.h / 2); c.fillStyle = ink.mut; c.fillText(String(sum(1, i)), o.x + 16 + c.measureText(`${ENDS[i][0]} `).width + 4, o.y + o.h / 2) })
      c.globalAlpha = 1
    }
    read(); lay()
    const still = !motionOK()
    const again = () => { read(); lay(); if (still) draw(0) }
    const ro = new ResizeObserver(again); ro.observe(cv); addEventListener('apex-theme', again); document.fonts?.ready.then(again)
    if (still) { draw(0); return () => { ro.disconnect(); removeEventListener('apex-theme', again) } }
    const box = root.querySelector('.track-c')
    const off = scene(root, (p, raw) => {
      seen = raw > -0.6 && raw < 1.4; grow = smooth((raw + 0.12) / 0.6)
      const inn = smooth((raw + 0.1) / 0.16), gone = smooth((raw - 0.92) / 0.16)
      box.style.opacity = String(inn * (1 - gone)); box.style.transform = `perspective(1400px) rotateX(${lerp(26, 0, inn).toFixed(2)}deg) rotateY(${((p - 0.5) * -10).toFixed(2)}deg)`; box.dataset.on = box.style.opacity
      say.style.opacity = box.style.opacity; say.dataset.on = box.style.opacity; say.style.transform = `translate3d(${lerp(10, 0, inn).toFixed(2)}vw, 0, 0)`
    })
    const offTick = tick((d, t) => { if (seen) draw(t) })
    return () => { off(); offTick(); ro.disconnect(); removeEventListener('apex-theme', again) }
  }, [])
  const words = SITES.map((s, i) => `${s} ${sum(0, i)}`).join(', ')
  return (
    <section id="track" ref={act} data-s="4" className="act act-track" aria-labelledby="track-h">
      <div className="stage"><div className="wrap">
        <div className="say wide" data-clear="1">
          <h2 id="track-h">And it keeps track of every one.</h2>
          <p>From the site it went to, to how it ended. <span className="nb">Example data.</span></p>
        </div>
        <div className="track-c" data-clear=".95" role="img" aria-label={`Example: ${TOTAL} applications sent. By site: ${words}. By result: ${ENDS.map((e, i) => `${e[0]} ${sum(1, i)}`).join(', ')}.`}><canvas /></div>
      </div></div>
    </section>
  )
}
