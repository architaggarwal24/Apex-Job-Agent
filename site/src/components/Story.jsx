// The one orchestrated moment on the page: the four steps of an application scroll past
// a pinned window that shows that step happening in Apex. The rail on the left fills as
// you read; nothing else on the page moves on its own.
'use client'
import { useRef, useState } from 'react'
import { AnimatePresence, motion, useMotionValueEvent, useScroll, useSpring } from 'motion/react'
import { ShieldCheck } from 'lucide-react'
import Mark from './Mark'

const STEPS = [
  { t: 'It finds roles that fit', p: 'Apex searches LinkedIn, Indeed, Naukri, public job feeds and the company boards you follow, and drops anything you have already seen.' },
  { t: 'It scores each one against you', p: 'Every new role gets a fit score with a reason. Roles below your threshold are set aside, so you only spend time on the good ones.' },
  { t: 'It fills the application', p: 'Your profile, your saved answers and a tailored resume go into the form. Anything it had to draft is marked so you can check it.' },
  { t: 'You approve, then it sends', p: 'You see every field and where each value came from. Nothing is submitted until you press approve.' },
]

const JOBS = [
  ['N', 'Backend Engineer', 'Northwind, Bengaluru', 91],
  ['T', 'Platform Engineer', 'Tessellate, remote', 84],
  ['L', 'Software Engineer II', 'Lumen Labs, Pune', 77],
  ['Q', 'Senior Data Analyst', 'Quarry, remote', 24],
]
const FIELDS = [
  ['Full name', 'Your name', 'Profile'],
  ['Email', 'you@example.com', 'Profile'],
  ['Notice period', '30 days', 'Answer bank'],
  ['Expected salary', '₹28 LPA', 'Answer bank'],
  ['Resume', 'Backend - Nov.pdf', 'Picked for this role'],
  ['Why Northwind?', 'I have spent three years building payment APIs…', 'AI draft'],
]

const fade = { initial: { opacity: 0, y: 8 }, animate: { opacity: 1, y: 0 }, exit: { opacity: 0, y: -8 }, transition: { duration: 0.3, ease: [0.2, 0.8, 0.2, 1] } }

function Screen({ step }) {
  if (step <= 1) {
    return (
      <motion.div key="jobs" {...fade}>
        {JOBS.map(([c, t, s, n], i) => {
          const scored = step === 1
          const low = scored && n < 30
          return (
            <motion.div key={t} className={`jrow ${scored ? (low ? 'lo' : 'hi') : ''}`} initial={{ opacity: 0 }} animate={{ opacity: low ? 0.45 : 1 }}
                        transition={{ delay: step === 0 ? i * 0.08 : 0, duration: 0.3 }}>
              <span className="co">{c}</span>
              <span className="t"><b>{t}</b><small>{s}</small></span>
              {scored ? (low ? <span className="tag skip">Below 30, set aside</span> : <span className="sc">{n}</span>)
                : <span className="tag">new</span>}
            </motion.div>)
        })}
      </motion.div>)
  }
  return (
    <motion.div key="form" {...fade}>
      {FIELDS.map(([k, v, src], i) => (
        <motion.div key={k} className={`frow ${src === 'AI draft' ? 'flag' : ''}`} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: step === 2 ? 0.1 + i * 0.12 : 0, duration: 0.3 }}>
          <span className="k">{k}</span><span className="v">{v}</span>
          <span className={`tag ${src === 'AI draft' ? 'ai' : ''}`}>{src}</span>
        </motion.div>))}
      <AnimatePresence>
        {step === 3 && (
          <motion.div className="gate" key="gate" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
                      transition={{ duration: 0.35, ease: [0.2, 0.8, 0.2, 1] }}>
            <ShieldCheck size={18} aria-hidden="true" />
            <span className="m"><b>Waiting for you.</b> 1 AI draft to check.</span>
            <span className="ed">Edit</span><span className="go">Approve &amp; send</span>
          </motion.div>)}
      </AnimatePresence>
    </motion.div>)
}

export default function Story() {
  const ref = useRef(null)
  const [step, setStep] = useState(0)
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start 60%', 'end 60%'] })
  const fill = useSpring(scrollYProgress, { stiffness: 140, damping: 30, mass: 0.4 })
  useMotionValueEvent(scrollYProgress, 'change', v => setStep(Math.min(STEPS.length - 1, Math.max(0, Math.floor(v * STEPS.length)))))
  const title = ['New roles', 'Scored for you', 'Application for Northwind', 'Review for Northwind'][step]
  return (
    <div className="story-grid" ref={ref}>
      <ol className="steps" aria-label="How an application moves">
        <span className="steps-rail" aria-hidden="true"><motion.i style={{ scaleY: fill }} /></span>
        {STEPS.map((s, i) => (
          <li key={s.t} className={`step ${i === step ? 'on' : ''}`} style={{ listStyle: 'none' }}>
            <span className="n">Step {i + 1} of 4</span>
            <h3>{s.t}</h3>
            <p>{s.p}</p>
          </li>))}
      </ol>
      <div className="stage" aria-hidden="true">
        <div className="panel">
          <div className="panel-bar"><Mark /><b>Apex</b><span>{title}</span>
            <em>{step === 3 ? 'ready to review' : step === 2 ? 'filling…' : step === 1 ? '3 to look at' : 'found 4'}</em></div>
          <div className="panel-body"><AnimatePresence mode="wait"><Screen key={step <= 1 ? 'jobs' : 'form'} step={step} /></AnimatePresence></div>
        </div>
      </div>
    </div>
  )
}
