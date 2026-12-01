'use client'
// The site's one bar: the mark on the left, one link on the right. Sections are reached by
// scrolling, so there is nothing else to choose between (Hick's law).
import Link from 'next/link'
import Mark from './Mark'
import { useSignedInHint } from '@/lib/signedIn'

export default function Nav() {
  const signedIn = useSignedInHint()
  return (
    <header className="nav">
      <div className="nav-in">
        <Link href="/" className="brand" aria-label="Apex home"><Mark /><span>Apex</span></Link>
        {signedIn
          ? <Link className="nav-link" href="/dashboard/">Dashboard</Link>
          : <Link className="nav-link" href="/signin/">Sign in</Link>}
      </div>
    </header>
  )
}
