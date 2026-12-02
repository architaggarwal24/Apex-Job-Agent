'use client'
// The site's one bar: the mark on the left; the light or dark switch and one link on the
// right. On the home page it floats over the opening (over), and gains its background once
// the page moves.
import Link from 'next/link'
import Mark from './Mark'
import ThemeSwitch from './ThemeSwitch'
import { useSignedInHint } from '@/lib/signedIn'

export default function Nav({ over = false }) {
  const signedIn = useSignedInHint()
  return (
    <header className={`nav${over ? ' over' : ''}`}>
      <div className="nav-in">
        <Link href="/" className="brand" aria-label="Apex home"><Mark /><span>Apex</span></Link>
        <div className="nav-end">
          <ThemeSwitch />
          {signedIn
            ? <Link className="nav-link" href="/dashboard/">Dashboard</Link>
            : <Link className="nav-link" href="/signin/">Sign in</Link>}
        </div>
      </div>
    </header>
  )
}
