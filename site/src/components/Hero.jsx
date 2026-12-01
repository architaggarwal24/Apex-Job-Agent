'use client'
// The hero: the name set edge to edge, the app in front of it, four facts in the corners and
// one small dock holding every control (the appearance swatches, the price, one button).
// The swatches swap the picture with a view transition (under 300ms, none when motion is
// reduced). Until one is pressed, the picture follows the system's light or dark mode.
import { useEffect, useState } from 'react'
import { flushSync } from 'react-dom'
import Link from 'next/link'
import Pic from './Pic'
import { FACTS, SITE, downloads } from '@/lib/site'

const SHOT = { widths: [720, 1080, 1440, 2160], width: 2880, height: 1800,
  sizes: '(max-width: 720px) 92vw, (max-width: 1280px) 52vw, 680px',
  alt: 'The Applications screen in Apex: a Full Stack Developer role at Pinecrest with a fit score of 94, the roles up next, the queue, and two that need you. Example data.' }

export default function Hero() {
  const [look, setLook] = useState(null)           // null = follow the system
  const [system, setSystem] = useState('light')
  useEffect(() => {
    const mq = matchMedia('(prefers-color-scheme: dark)')
    const on = () => setSystem(mq.matches ? 'dark' : 'light')
    on(); mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [])
  const shown = look || system
  const pick = value => {
    if (value === shown) return
    const go = () => flushSync(() => setLook(value))
    if (document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches) document.startViewTransition(go)
    else go()
  }
  const [main] = downloads()

  return (
    <section className="hero" aria-labelledby="hero-h">
      <div className="hero-top grid12">
        <p className="hero-line">Fills job applications from your own answers, then waits for your yes.</p>
        <dl className="spec hero-tr"><dt>Runs on</dt><dd>{FACTS.windows}</dd></dl>
      </div>

      <div className="hero-stage">
        <h1 id="hero-h" className="hero-title">Apex</h1>
        <figure className="hero-cutout">
          <div className="cutout-frame">
            {look
              ? <Pic key={look} name={`triage-${look}`} {...SHOT} priority />
              : <Pic name="triage-light" dark="triage-dark" {...SHOT} priority />}
            <span className="cutout-sweep" aria-hidden="true" />
          </div>
          <span className="cutout-contact" aria-hidden="true" />
        </figure>
      </div>

      <div className="hero-bottom grid12">
        <dl className="spec hero-bl"><dt>Thinks with</dt><dd>{FACTS.providers} AI providers, or a model on your computer</dd></dl>
        <div className="dock" role="group" aria-label="Get Apex">
          <div className="swatches" role="radiogroup" aria-label="Preview appearance">
            {['light', 'dark'].map(v => (
              <button key={v} type="button" role="radio" aria-checked={shown === v} className={`swatch ${v}`}
                      aria-label={v === 'light' ? 'Light' : 'Dark'} title={v === 'light' ? 'Light' : 'Dark'} onClick={() => pick(v)} />
            ))}
          </div>
          <span className="dock-price">{SITE.price || `Version ${SITE.version}`}</span>
          {main
            ? <a className="btn primary" href={main.href}>Download for Windows</a>
            : <Link className="btn primary" href="/signup/">Join the early access</Link>}
        </div>
        <dl className="spec hero-br"><dt>Installer</dt><dd>About {FACTS.installerMb} MB<sup><a href="#fn-1" aria-label="Note 1">1</a></sup></dd></dl>
      </div>
    </section>
  )
}
