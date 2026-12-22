// src/film/film.js - the page's one clock.
//
// One requestAnimationFrame loop: it smooths the scroll position, tells every scene how far
// it is, and draws the world. Scenes subscribe; nothing else on the page listens to scroll.
//
// Three things can stop the motion:
//   reduced motion   html.moving is never set, no loop runs, every scene shows its finished state
//   Pause motion     (the button in the bar) html.paused: time stops, scrolling still works
//   the stop         html.halt: the page itself holds still until you press Approve
'use client'

const scenes = new Set(), ticks = new Set(), stateSubs = new Set()
let world = null, raf = 0, last = 0, y = 0, vy = 0, vh = 0, vw = 0, tops = [], sections = []
let clock = 0, rate = 1, intro = 0, introOn = false, sent = 0, sentOn = false, pulse = 0, px = 0, py = 0, gx = 0, gy = 0, gust = 0, bank = 0
const clear = { x: 0.3, y: 0.5, w: 0.4, h: 0.4, k: 0 }
let clearEls = [], state = '', slow = 0, dprCap = 1.75, started = false, hidden = false

export const clamp01 = x => (x < 0 ? 0 : x > 1 ? 1 : x)
export const smooth = x => { x = clamp01(x); return x * x * (3 - 2 * x) }
export const range = (x, a, b) => clamp01((x - a) / (b - a))
export const lerp = (a, b, t) => a + (b - a) * t
export const out = x => 1 - (1 - clamp01(x)) ** 3

const root = () => document.documentElement
export const motionOK = () => typeof window !== 'undefined' && root().classList.contains('moving')
export const paused = () => root().classList.contains('paused')

// scene(el, fn): fn(p, raw, vh). p runs 0 to 1 while the scene's stage is held on screen; raw is
// the same number unclamped, below 0 on the way in and above 1 on the way out.
export function scene(el, fn) {
  const g = { el, fn, top: 0, h: 1 }
  scenes.add(g); start(); measure()
  return () => scenes.delete(g)
}
// tick(fn): fn(dt, time) every frame, with dt 0 while the page is held or paused.
export function tick(fn) { ticks.add(fn); start(); return () => ticks.delete(fn) }
export function onState(fn) { stateSubs.add(fn); fn(state || 'Searching'); return () => stateSubs.delete(fn) }
export function setWorld(w) { world = w; if (w) { resizeWorld(); introOn = true } }
export function approve() { sentOn = true; root().classList.add('sent') }
export function unapprove() { sentOn = false; sent = 0; pulse = 0; root().classList.remove('sent') }
export const isSent = () => sentOn

function resizeWorld() { world?.resize(vw, vh, Math.min(window.devicePixelRatio || 1, dprCap)) }
function measure() {
  vw = window.innerWidth
  const probe = document.querySelector('.film-size')            // 100lvh: does not change with a phone's address bar
  vh = probe?.offsetHeight || window.innerHeight
  const sy = window.scrollY
  scenes.forEach(g => { const r = g.el.getBoundingClientRect(); g.top = r.top + sy; g.h = g.el.offsetHeight })
  sections = [...document.querySelectorAll('[data-s]')]
  tops = sections.map(e => e.getBoundingClientRect().top + sy)
  tops.push(document.documentElement.scrollHeight - vh * 0.98)
  clearEls = [...document.querySelectorAll('[data-clear]')]
}

const STATES = [[0, 'Searching'], [1, 'Sorting'], [1.95, 'Filling'], [2.93, 'Waiting for you'], [3.98, 'Sent'], [4.95, 'Working'], [7.9, 'Ready']]

function readClear() {                                           // where the words are now, so the world can dim behind them
  let x0 = 1, y0 = 1, x1 = 0, y1 = 0, k = 0
  for (const e of clearEls) {
    const r = e.getBoundingClientRect()
    if (r.bottom < 0 || r.top > vh || !r.width) continue
    const o = parseFloat(e.dataset.on ?? '1')
    if (o < 0.05) continue
    x0 = Math.min(x0, r.left / vw); x1 = Math.max(x1, r.right / vw); y0 = Math.min(y0, r.top / vh); y1 = Math.max(y1, r.bottom / vh); k = Math.max(k, o * parseFloat(e.dataset.clear || '1'))
  }
  if (k > 0) {
    x0 = Math.max(-0.1, x0); x1 = Math.min(1.1, x1); y0 = Math.max(-0.1, y0); y1 = Math.min(1.1, y1)
    const e = clear.k < 0.02 ? 1 : 0.14
    clear.x = lerp(clear.x, (x0 + x1) / 2, e); clear.y = lerp(clear.y, (y0 + y1) / 2, e); clear.w = lerp(clear.w, x1 - x0, e); clear.h = lerp(clear.h, y1 - y0, e)
  }
  clear.k = lerp(clear.k, k, 0.12)
}

function frame(now) {
  raf = requestAnimationFrame(frame)
  if (hidden) return
  const dt = Math.min(0.05, (now - last) / 1000 || 0.016); last = now
  const target = window.scrollY, before = y
  y += (target - y) * (1 - Math.exp(-dt * 9)); if (Math.abs(target - y) < 0.3) y = target
  vy = lerp(vy, (y - before) / Math.max(dt, 0.001) / vh, 0.15)
  let i = 0; while (i < sections.length - 1 && y >= tops[i + 1]) i++
  const s = sections.length ? Math.max(0, i + clamp01((y - tops[i]) / Math.max(1, tops[i + 1] - tops[i]))) : 0

  // the stop: time itself slows to nothing, and only your answer (or scrolling on) starts it
  const holding = s > 2.98 && s < 3.97 && !sentOn
  const want = paused() || holding ? 0 : 1
  rate += (want - rate) * (1 - Math.exp(-dt * (want ? 2.2 : 4))); if (rate < 0.004 && !want) rate = 0
  const halted = holding && rate < 0.5
  if (halted !== root().classList.contains('halt')) root().classList.toggle('halt', halted)
  const d = dt * rate; clock += d * (sentOn && s < 4.3 ? 1.5 : 1)
  if (introOn) intro = Math.min(1, intro + dt / 2.6)
  if (sentOn) { sent = Math.min(1, sent + dt / 2.4); pulse = pulse >= 1 ? 1 : Math.min(1, pulse + dt / 2.1) }

  px = lerp(px, gx, 0.05); py = lerp(py, gy, 0.05)
  if (Math.abs(px - gx) < 0.002) px = gx
  gust = lerp(gust, (px - gx) * -0.5, 0.06); bank = lerp(bank, clamp01(Math.abs(vy) / 5) * Math.sign(vy) * 0.022, 0.08); if (Math.abs(bank) < 1e-4) bank = 0; if (Math.abs(gust) < 1e-3) gust = 0

  const name = STATES.reduce((a, [at, n]) => (s >= at ? n : a), 'Searching')
  const say = name === 'Waiting for you' && sentOn ? 'Sent' : name
  if (say !== state) { state = say; stateSubs.forEach(fn => fn(say)) }

  scenes.forEach(g => { const raw = (y - g.top) / Math.max(1, g.h - vh); if (raw > -1.6 && raw < 2.6) g.fn(clamp01(raw), raw, vh, vw) })
  ticks.forEach(fn => fn(d, clock, vy))
  if (world) {
    readClear()
    try { world.draw({ s, dt, time: clock, intro: smooth(intro), clear, px, py, gust, bank, sent: smooth(sent), pulse: sentOn && pulse < 1 ? pulse : 0, still: 1 - rate }) } catch { world = null; root().classList.add('flat'); return }   // no picture is better than a broken page
    // a slow machine gets fewer pixels before it gets fewer frames
    if (intro >= 1) { slow = lerp(slow, dt, 0.03); if (slow > 0.026 && dprCap > 0.8) { dprCap = Math.max(0.8, dprCap - 0.25); slow = 0.016; resizeWorld() } }
  }
}

export function start() {
  if (started || !motionOK()) return
  started = true; vh = window.innerHeight; vw = window.innerWidth; y = window.scrollY
  let lastW = vw
  addEventListener('resize', () => { if (matchMedia('(pointer: coarse)').matches && innerWidth === lastW) return; lastW = innerWidth; measure(); resizeWorld() }, { passive: true })
  addEventListener('pointermove', e => { if (e.pointerType === 'mouse') { gx = (e.clientX / vw) * 2 - 1; gy = (e.clientY / vh) * 2 - 1 } }, { passive: true })
  // Tabbing to something in a held scene goes to the moment that scene shows it (data-at, a share of the scene)
  document.addEventListener('focusin', e => {
    const act = e.target.closest?.('.act'); if (!act || !e.target.matches(':focus-visible')) return
    const top = act.getBoundingClientRect().top + window.scrollY, go = top + (act.offsetHeight - vh) * parseFloat(act.dataset.at || '0.5')
    if (Math.abs(window.scrollY - go) > vh * 0.3) { window.scrollTo({ top: go, behavior: 'instant' }); y = go }
  })
  document.addEventListener('visibilitychange', () => { hidden = document.hidden; last = performance.now() })
  new ResizeObserver(() => measure()).observe(document.body)
  document.fonts?.ready.then(measure)
  measure(); last = performance.now(); raf = requestAnimationFrame(frame)
}
export function stop() { cancelAnimationFrame(raf); started = false; world = null; intro = 0; introOn = false; root().classList.remove('halt', 'sent') ; sentOn = false; sent = 0; pulse = 0 }
export const lamp = () => world?.lampOnScreen()
export const size = () => ({ vw, vh })
