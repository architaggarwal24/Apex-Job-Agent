import Link from 'next/link'
import Shell from '@/components/Shell'
export default function NotFound() {
  return <Shell><div className="auth"><h1>That page is not here</h1><p className="sub">The link may be old or mistyped.</p>
    <Link className="btn primary" href="/">Go to the home page</Link></div></Shell>
}
