import Link from 'next/link'
import { LEGAL, SITE } from '@/lib/site'

// One line: the copyright and the legal pages. No link columns, no newsletter.
export default function Footer() {
  return (
    <footer className="foot">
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
