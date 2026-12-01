import Link from 'next/link'
import Mark from './Mark'
import { LEGAL, SITE } from '@/lib/site'

export default function Footer() {
  return (
    <footer className="foot">
      <div className="foot-in">
        <div className="who">
          <Link href="/" className="brand"><Mark /><span>Apex</span></Link>
          <p>A job-search agent that runs on your own computer. Made by {SITE.publisher} in {SITE.jurisdiction}.</p>
          <p>© 2026 {SITE.publisher}. All rights reserved.</p>
        </div>
        <nav aria-label="Product">
          <Link href="/#where">Where it works</Link><Link href="/#how">How it works</Link><Link href="/#privacy">Your data</Link><Link href="/#questions">Questions</Link>
          <Link href="/dashboard/">Dashboard</Link>
        </nav>
        <nav aria-label="Legal">{LEGAL.map(([href, label]) => <Link key={href} href={href}>{label}</Link>)}</nav>
        {SITE.contact && <nav aria-label="Contact"><a href={`mailto:${SITE.contact}`}>{SITE.contact}</a></nav>}
      </div>
    </footer>
  )
}
