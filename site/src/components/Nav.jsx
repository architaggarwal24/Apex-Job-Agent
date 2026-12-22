'use client'
// The site's one bar: the mark; on the home page, what the agent is doing; then pause, theme
// and one link. On the home page it floats over the film and gains its glass once you scroll.
import Link from 'next/link'
import Mark from './Mark'
import MotionSwitch from './MotionSwitch'
import Status from './Status'
import ThemeSwitch from './ThemeSwitch'
import { useSignedInHint } from '@/lib/signedIn'

export default function Nav({ over = false }) {
  const signedIn = useSignedInHint()
  return (
    <header className={`nav${over ? ' over' : ''}`}>
      <div className="nav-in">
        <Link href="/" className="brand" aria-label="Apex home"><Mark /><span>Apex</span></Link>
        {over && <Status />}
        <div className="nav-end">
          {over && <MotionSwitch />}
          <ThemeSwitch />
          {signedIn
            ? <Link className="nav-link" href="/dashboard/">Dashboard</Link>
            : <Link className="nav-link" href="/signin/">Sign in</Link>}
        </div>
      </div>
    </header>
  )
}
