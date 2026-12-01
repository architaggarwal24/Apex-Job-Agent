import Shell from './Shell'
import { SITE } from '@/lib/site'

export const Contact = () => SITE.contact
  ? <a href={`mailto:${SITE.contact}`}>{SITE.contact}</a>
  : <span>the contact address published on this site</span>

export default function Legal({ title, children }) {
  return (
    <Shell>
      <article className="legal">
        <h1>{title}</h1>
        <p className="meta">Last updated {SITE.updated}. Published by {SITE.publisher}, {SITE.jurisdiction}.</p>
        {children}
      </article>
    </Shell>
  )
}
