// The first screen: the name, written out in the dark, one sentence and one button under it.
// The name itself is <Thread> (fixed behind the page, so it can become the mark as you
// scroll); the real heading for screen readers and search is the h1 here.
import Link from 'next/link'
import Thread from './Wordmark'
import { FACTS, SITE, downloads } from '@/lib/site'

export default function Opening() {
  const [main] = downloads()
  return (
    <section className="opening" aria-labelledby="opening-h">
      <Thread />
      <h1 id="opening-h" className="sr">Apex</h1>
      <div className="opening-say">
        <p className="opening-line">Finds the jobs, fills the applications, and waits for your yes.</p>
        <div className="opening-act">
          {main
            ? <a className="btn primary lg" href={main.href}>Download for Windows</a>
            : <Link className="btn primary lg" href="/signup/">Join the early access</Link>}
          <p className="opening-meta">{SITE.price ? `${SITE.price} for ` : 'For '}{FACTS.windows}</p>
        </div>
      </div>
    </section>
  )
}
