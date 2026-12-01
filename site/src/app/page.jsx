import Link from 'next/link'
import Nav from '@/components/Nav'
import Footer from '@/components/Footer'
import Hero from '@/components/Hero'
import Dissection from '@/components/Dissection'
import Convert from '@/components/Convert'
import Pic from '@/components/Pic'
import { FACTS, SITE } from '@/lib/site'

// The spec table: what you would check before installing. Measured numbers carry a note.
const SPECS = [
  ['Runs on', FACTS.windows],
  ['Installer', <>About {FACTS.installerMb} MB<sup><a href="#fn-1" aria-label="Note 1">1</a></sup></>],
  ['Version', SITE.version],
  ['Your data', 'On your computer, in %APPDATA%\\com.apex.desktop. Keys and saved logins are encrypted.'],
  ['AI', 'Anthropic, OpenAI, Google Gemini, NVIDIA, OpenRouter, or a local model through Ollama. Your key stays on your computer.'],
  ['Applies on', <>{FACTS.sites} application systems and job boards<sup><a href="#fn-2" aria-label="Note 2">2</a></sup></>],
  ['Before it sends', 'Your approval, on every application. Auto-submit is off unless you turn it on.'],
  ['LinkedIn and Indeed', 'Assist mode: Apex fills the form and you press submit on the site.'],
  ['Account', <>Optional. Syncs {FACTS.syncedFields} profile fields and a summary of each application<sup><a href="#fn-3" aria-label="Note 3">3</a></sup></>],
  ['Licence', <Link className="link" href="/eula/">Licence agreement</Link>],
]

export default function Home() {
  return (
    <>
      <Nav />
      <main id="main" className="home">
        <Hero />

        <section className="thesis grid12" aria-label="What Apex does">
          <p>Apex finds roles that fit, fills each form from answers you already gave, and sends nothing until you approve it.</p>
        </section>

        <Dissection />

        <figure className="macro">
          <Pic name="macro-light" dark="macro-dark" widths={[1280, 2160, 3360]} width={3360} height={1224} sizes="100vw"
               imgClassName="macro-img"
               alt="Close up: the question Why do you want to join Brightwell, with an answer Apex wrote, marked AI at 40 percent confidence and flagged for you to check." />
          <figcaption>An answer Apex wrote itself, flagged at 40% confidence for you to check.</figcaption>
        </figure>

        <section className="split split-75 grid12" aria-labelledby="sites-h">
          <Pic className="split-pic" name="card-light" dark="card-dark" widths={[640, 1040, 1560, 1830]} width={1830} height={1476}
               sizes="(max-width: 860px) 92vw, 56vw"
               alt="A role card in Apex: Full Stack Developer at Pinecrest, applies on Greenhouse, fit score 94. Example data." />
          <div className="split-say">
            <p className="metric" id="sites-h">{FACTS.sites}</p>
            <p>application systems and job boards Apex recognises, from Greenhouse and Lever to Workday and Naukri.
              Anywhere else, it stops before typing a thing.<sup><a href="#fn-2" aria-label="Note 2">2</a></sup></p>
          </div>
        </section>

        <section className="split split-48 grid12" aria-labelledby="sync-h">
          <div className="split-say">
            <p className="metric" id="sync-h">{FACTS.syncedFields}</p>
            <p>profile fields are all that ever leave your computer, and only if you sign in to sync.
              Your salary, date of birth and form answers stay where they are.<sup><a href="#fn-3" aria-label="Note 3">3</a></sup></p>
          </div>
          <Pic className="split-pic" name="sync-light" dark="sync-dark" widths={[880, 1640, 2376]} width={2376} height={564}
               sizes="(max-width: 860px) 92vw, 62vw"
               alt="The list in Apex's settings of what is sent when you sync, and what never is." />
        </section>

        <section className="specs grid12" aria-labelledby="specs-h">
          <h2 id="specs-h">Specifications</h2>
          <table>
            <tbody>
              {SPECS.map(([k, v]) => <tr key={k}><th scope="row">{k}</th><td>{v}</td></tr>)}
            </tbody>
          </table>
          <ol className="notes">
            <li id="fn-1">Apex_0.1.0_x64-setup.exe, 99,221,730 bytes, built on 27 November 2026. A later build may differ slightly.</li>
            <li id="fn-2">Counted from the list Apex 0.1.0 checks before it fills a form: the job&apos;s own site, the company&apos;s site, or one of these.</li>
            <li id="fn-3">Apex 0.1.0. The <Link className="link" href="/privacy/">privacy policy</Link> names each field.</li>
          </ol>
        </section>

        {SITE.review && (
          <figure className="pull grid12">
            <blockquote><p>{SITE.review.text}</p></blockquote>
            <figcaption className="mut">{SITE.review.name}{SITE.review.role ? `, ${SITE.review.role}` : ''}</figcaption>
          </figure>
        )}

        <Convert />
      </main>
      <Footer wordmark />
    </>
  )
}
