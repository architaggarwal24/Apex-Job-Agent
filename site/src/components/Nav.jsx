'use client'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import Mark from './Mark'
import { useSession } from '@/lib/useSession'

export default function Nav({ home = false }) {
  const [scrolled, setScrolled] = useState(!home)
  const session = useSession()
  useEffect(() => {
    if (!home) return undefined
    const on = () => setScrolled(window.scrollY > 24)
    on(); window.addEventListener('scroll', on, { passive: true })
    return () => window.removeEventListener('scroll', on)
  }, [home])
  return (
    <header className={`nav ${scrolled ? 'scrolled' : ''}`}>
      <div className="nav-in">
        <Link href="/" className="brand" aria-label="Apex home"><Mark /><span>Apex</span></Link>
        <nav className="nav-links" aria-label="Site">
          <Link href="/#where">Where it works</Link>
          <Link href="/#how">How it works</Link>
          <Link href="/#privacy">Your data</Link>
          <Link href="/#questions">Questions</Link>
        </nav>
        <div className="nav-end">
          {session ? <Link className="btn sm primary" href="/dashboard/">Dashboard</Link> : <>
            <Link className="btn sm ghost" href="/signin/">Sign in</Link>
            <Link className="btn sm" href="/signup/">Create account</Link></>}
        </div>
      </div>
    </header>
  )
}
