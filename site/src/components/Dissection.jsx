'use client'
// The review screen pinned on one side (55%), three short chapters scrolling past on the other
// (45%). The chapter in the middle of the window outlines its part of the screen with a 1px line.
// Without JavaScript the chapters read in order and no part is outlined.
import { useEffect, useRef, useState } from 'react'
import Pic from './Pic'

// Each part as a box on the 1440 x 900 screenshot, in percent: left, top, width, height.
const CHAPTERS = [
  { box: [18.2, 21.4, 20.2, 23.2], title: 'It finds roles and scores the fit',
    text: 'Apex searches the boards you choose and scores each role against your resume, so the best ones wait at the top for you.' },
  { box: [41, 36.3, 55.2, 46], title: 'It fills the form from your answers',
    text: 'Your profile first, then answers you saved, then what you said for this job. Every field shows where its value came from.' },
  { box: [41, 29.6, 55.2, 21.4], title: 'It stops until you approve',
    text: 'Anything it wrote itself is flagged. Nothing is sent until you press Approve, unless you switch on auto-submit.' },
]

export default function Dissection() {
  const [active, setActive] = useState(-1)
  const refs = useRef([])
  useEffect(() => {
    const io = new IntersectionObserver(entries => {
      for (const e of entries) if (e.isIntersecting) setActive(Number(e.target.dataset.i))
    }, { rootMargin: '-45% 0px -45% 0px' })
    refs.current.forEach(el => el && io.observe(el))
    return () => io.disconnect()
  }, [])
  return (
    <section className="dissect grid12" aria-label="How an application moves">
      <figure className="dissect-fig">
        <div className="dissect-frame">
          <Pic name="review-light" dark="review-dark" widths={[720, 1080, 1440, 2160]} width={2880} height={1800}
               sizes="(max-width: 860px) 92vw, 54vw"
               alt="The review screen: two applications to review, and the Brightwell form with seven fields, each with its source and confidence; the AI-written answer is flagged. Example data." />
          {CHAPTERS.map((c, i) => (
            <span key={i} className={`dissect-hl ${active === i ? 'on' : ''}`} aria-hidden="true"
                  style={{ left: `${c.box[0]}%`, top: `${c.box[1]}%`, width: `${c.box[2]}%`, height: `${c.box[3]}%` }} />
          ))}
        </div>
      </figure>
      <div className="dissect-text">
        {CHAPTERS.map((c, i) => (
          <article key={i} className={`chapter ${active === i ? 'on' : ''}`} data-i={i} ref={el => { refs.current[i] = el }}>
            <h3>{c.title}</h3>
            <p>{c.text}</p>
          </article>
        ))}
      </div>
    </section>
  )
}
