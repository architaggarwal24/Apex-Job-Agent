import Link from 'next/link'
import Nav from '@/components/Nav'
import Footer from '@/components/Footer'
import Opening from '@/components/Opening'
import Sort from '@/components/Sort'
import Form from '@/components/Form'
import Stop from '@/components/Stop'
import Reel from '@/components/Reel'
import Close from '@/components/Close'
import { FACTS, SITE } from '@/lib/site'

// One scroll, in the order of an application: the name, the roles sorting themselves, the
// form filling itself (the longest stretch), the stop before sending, the app itself, the
// facts, and the name again with the download.
const SPECS = [
  ['Runs on', FACTS.windows],
  ['Installer', <>About {FACTS.installerMb} MB<sup><a href="#fn-1" aria-label="Note 1">1</a></sup></>],
  ['Version', `${SITE.version}${SITE.price ? `, ${SITE.price.toLowerCase()}` : ''}`],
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
      <Nav over />
      <main id="main" className="home">
        <Opening />
        <Sort />

        <section className="reach grid12" aria-labelledby="reach-h">
          <p className="reach-n" id="reach-h">{FACTS.sites}</p>
          <p className="reach-say">application systems and job boards it can fill, from Greenhouse and Lever to Workday and Naukri.
            Anywhere else, it stops before typing a thing.<sup><a href="#fn-2" aria-label="Note 2">2</a></sup></p>
        </section>

        <Form />
        <Stop />
        <Reel />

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

        <Close />
      </main>
      <Footer />
    </>
  )
}
