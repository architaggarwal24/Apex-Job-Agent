// src/lib/scroll.js - one scroll loop for the home page.
//
// Every moving part subscribes here instead of listening to scroll itself, so a frame is one
// read of scrollY and one pass over the subscribers, run inside requestAnimationFrame and
// only when something moved. Positions are measured once (and again on resize), never per
// frame, so scrolling never forces layout. Nothing here runs when motion is reduced: the
// page's resting state is the finished one, written in CSS.
'use client'

const subs = new Set()
const measures = new Set()
let raf = 0
let started = false
let vh = 0
let lastW = 0

const clamp01 = x => (x < 0 ? 0 : x > 1 ? 1 : x)
export const smooth = x => { x = clamp01(x); return x * x * (3 - 2 * x) }
export const range = (x, a, b) => clamp01((x - a) / (b - a))
export const lerp = (a, b, t) => a + (b - a) * t

export function motionOK() {
  return typeof window !== 'undefined' && document.documentElement.classList.contains('moving')
    && !matchMedia('(prefers-reduced-motion: reduce)').matches
}

function frame() {
  raf = 0
  const y = window.scrollY
  subs.forEach(fn => fn(y, vh))
}
export function request() { if (!raf) raf = requestAnimationFrame(frame) }

function measureAll() { vh = window.innerHeight; measures.forEach(m => m()) }

function start() {
  if (started) return
  started = true
  vh = window.innerHeight
  lastW = window.innerWidth
  addEventListener('scroll', request, { passive: true })
  addEventListener('resize', () => {
    // A phone's address bar changes the height as you scroll; re-measuring on that would make
    // the page jump under your thumb. Only a width change (or a desktop resize) re-measures.
    const coarse = matchMedia('(pointer: coarse)').matches
    if (coarse && window.innerWidth === lastW) return
    lastW = window.innerWidth
    measureAll(); request()
  }, { passive: true })
  if ('ResizeObserver' in window) new ResizeObserver(() => { measureAll(); request() }).observe(document.body)
  if (document.fonts?.ready) document.fonts.ready.then(() => { measureAll(); request() })
}

// track(el, 'pin' | 'flow', fn): fn(p, y, vh, raw) with p from 0 to 1 (raw is unclamped, so a
// subscriber can start a little before an act pins).
//   pin:  0 when the act's top reaches the top of the screen, 1 when its stage lets go.
//   flow: 0 when the element's top enters at the bottom, 1 when its bottom leaves at the top.
// Returns an unsubscribe function.
export function track(el, mode, fn) {
  const g = { top: 0, h: 0 }
  const measure = () => { const r = el.getBoundingClientRect(); g.top = r.top + window.scrollY; g.h = el.offsetHeight }
  const sub = (y, h) => {
    const p = mode === 'pin' ? (y - g.top) / Math.max(1, g.h - h) : (y + h - g.top) / (g.h + h)
    fn(clamp01(p), y, h, p)
  }
  measures.add(measure)
  subs.add(sub)
  start()
  measure()
  request()
  return () => { subs.delete(sub); measures.delete(measure) }
}

// onFrame(fn): fn(y, vh) on every frame that scrolled.
export function onFrame(fn) {
  subs.add(fn); start(); request()
  return () => subs.delete(fn)
}

export function onMeasure(fn) {
  measures.add(fn); start(); fn()
  return () => measures.delete(fn)
}
