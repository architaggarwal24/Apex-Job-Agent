import Link from 'next/link'
import { Cloud, Download, HardDrive } from 'lucide-react'
import Nav from '@/components/Nav'
import Footer from '@/components/Footer'
import Story from '@/components/Story'
import Orbit from '@/components/Orbit'
import Marquee from '@/components/Marquee'
import SmoothScroll from '@/components/SmoothScroll'
import { SITE } from '@/lib/site'

const PRINCIPLES = [
  ['You approve every send', 'Nothing is submitted until you press approve, unless you switch on auto-submit yourself.'],
  ['Your search stays local', 'Profile, resumes, saved answers and job-site logins live on your computer.'],
  ['Bring your own AI', 'Anthropic, OpenAI, Gemini, NVIDIA, OpenRouter, or a local model through Ollama.'],
  ['It says why it stopped', 'A CAPTCHA, a login wall, a question it cannot answer: you get the reason, not silence.'],
  ['It remembers your answers', 'Answer a question once and it is answered the same way at the next company.'],
  ['It respects the sites', 'Assist mode on LinkedIn and Indeed, a daily limit and a pause between applications.'],
]

const FAQ = [
  ['Does Apex ever submit without me?', 'Not by default. Every application stops at a review screen. An advanced auto-submit option is off unless you turn it on, and even then it only covers sites where Apex has a track record of your approvals, with a daily cap.'],
  ['Where does my data live?', 'On your computer: your profile, resumes, saved answers, job-site logins and every application. If you sign in to an Apex account, only a summary syncs so you can see it on your dashboard.'],
  ['Which AI does it use?', 'The one you choose: Anthropic, OpenAI, Google Gemini, NVIDIA, OpenRouter, or a model running locally with Ollama. You bring your own key, and it stays on your computer.'],
  ['Is automating applications allowed?', 'Some job sites prohibit automation in their terms. That is why LinkedIn and Indeed use assist mode by default, where you submit yourself. Use Apex on your own accounts, keep the daily limit modest, and review what you send.'],
  ['What do I need to run it?', 'A Windows 10 or 11 computer, a Chromium-based browser, and an API key for one AI provider, or Ollama for a local model.'],
  ['Can I delete my account?', 'Yes, from the dashboard, at any time. That removes the account and everything synced to it. The data on your computer stays until you remove the app.'],
]

function Primary({ className = 'btn primary' }) {
  return SITE.download
    ? <a className={className} href={SITE.download}><Download aria-hidden="true" />Download for Windows</a>
    : <Link className={className} href="/signup/">Join the early access</Link>
}

export default function Home() {
  return (
    <>
      <SmoothScroll />
      <Nav home />
      <main id="main">
        <section className="hero" aria-labelledby="hero-h">
          <div className="wrap hero-grid">
            <div>
              <h1 id="hero-h">Applications filled. Sent when you approve.</h1>
              <p className="lead">A job-search agent on your computer that waits for your yes.</p>
              <div className="cta"><Primary /><Link className="btn" href="#how">See how it works</Link></div>
              <p className="fine">Windows 10 and 11. Bring your own AI key.</p>
            </div>
            <figure>
              <div className="shot">
                <picture>
                  <source srcSet="/app-triage-dark.webp" media="(prefers-color-scheme: dark)" />
                  <img src="/app-triage-light.webp" width="2560" height="1600" fetchPriority="high"
                       alt="Apex's Applications screen: a role card with a fit score of 90, a queue of four roles and two that need you." />
                </picture>
              </div>
              <figcaption className="shot-note">The Applications screen, with example data.</figcaption>
            </figure>
          </div>
        </section>

        <Marquee />

        <section className="sec" id="where" aria-labelledby="where-h">
          <div className="wrap">
            <div className="sec-head">
              <h2 id="where-h">It goes where the jobs are.</h2>
              <p className="intro">Job boards and public feeds to find roles, and the application systems companies use to collect them.</p>
            </div>
            <Orbit />
          </div>
        </section>

        <section className="sec story" id="how" aria-labelledby="how-h">
          <div className="wrap">
            <div className="sec-head">
              <h2 id="how-h">Four steps. Only the last one needs you.</h2>
              <p className="intro">Scroll through an application, from the first search to the moment you approve it.</p>
            </div>
            <Story />
          </div>
        </section>

        <section className="sec" aria-labelledby="trust-h">
          <div className="wrap">
            <h2 id="trust-h">Built to be trusted with your name.</h2>
            <div className="principles">
              {PRINCIPLES.map(([t, p]) => <div className="principle" key={t}><h3>{t}</h3><p>{p}</p></div>)}
            </div>
          </div>
        </section>

        <section className="sec" id="privacy" aria-labelledby="privacy-h">
          <div className="wrap">
            <div className="sec-head">
              <h2 id="privacy-h">Your search stays yours.</h2>
              <p className="intro">Apex works locally. An account is optional: sign in only to see your search on the web.</p>
            </div>
            <div className="split">
              <div>
                <h3><HardDrive aria-hidden="true" />Always on your computer</h3>
                <ul>
                  <li><b>Job-site logins</b> and browser sessions, encrypted</li>
                  <li><b>Your AI key</b>, encrypted, and every call it makes</li>
                  <li><b>Resumes, cover letters</b> and screenshots of filled forms</li>
                  <li><b>Saved answers</b> and what you typed into each application</li>
                  <li><b>Work authorization, sponsorship and diversity answers</b></li>
                </ul>
              </div>
              <div>
                <h3><Cloud aria-hidden="true" />Synced only if you sign in</h3>
                <ul>
                  <li><b>Profile basics</b>: name, contact, location, work and education</li>
                  <li><b>Each application</b>: role, company, place, source, stage, fit score and dates</li>
                  <li><b>The computer's name</b> and the Apex version</li>
                  <li>Sign out in the app to stop syncing. Delete your account here to erase it.</li>
                </ul>
              </div>
            </div>
          </div>
        </section>

        <section className="sec" id="questions" aria-labelledby="faq-h">
          <div className="wrap">
            <h2 id="faq-h">Questions</h2>
            <div className="faq">
              {FAQ.map(([q, a]) => <details key={q}><summary>{q}</summary><p>{a}</p></details>)}
            </div>
          </div>
        </section>

        <section className="close" aria-labelledby="close-h">
          <div className="wrap">
            <h2 id="close-h">Spend your time on interviews.</h2>
            <p>Apex does the forms. You decide what goes out.</p>
            <div className="cta"><Primary /><Link className="btn" href="/signin/">Sign in</Link></div>
          </div>
        </section>
      </main>
      <Footer />
    </>
  )
}
