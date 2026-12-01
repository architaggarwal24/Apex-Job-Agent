import Link from 'next/link'
import { LEGAL, SITE } from '@/lib/site'

// One line, under the wordmark on the home page and alone on the other pages. No link columns.
export default function Footer({ wordmark = false }) {
  return (
    <footer className="foot">
      {wordmark && <p className="foot-mark" aria-hidden="true"><span>Apex</span></p>}
      <div className="foot-in">
        <p>© 2026 {SITE.publisher}, {SITE.jurisdiction}.</p>
        <nav aria-label="Legal">
          {LEGAL.map(([href, label]) => <Link key={href} href={href}>{label}</Link>)}
          {SITE.contact && <a href={`mailto:${SITE.contact}`}>{SITE.contact}</a>}
        </nav>
      </div>
    </footer>
  )
}
