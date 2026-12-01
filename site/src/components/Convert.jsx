'use client'
// The closing strip: the price (or the version), the one choice there is (which installer)
// and one plain button. The choice only appears when the download link is a GitHub "latest
// release" page, so both files can be linked directly.
import { useState } from 'react'
import Link from 'next/link'
import { FACTS, SITE, downloads } from '@/lib/site'

export default function Convert() {
  const files = downloads()
  const [pick, setPick] = useState(files[0]?.id)
  const chosen = files.find(f => f.id === pick) || files[0]
  return (
    <section className="convert grid12" aria-labelledby="convert-h">
      <div className="convert-say">
        <h2 id="convert-h">Apex for Windows</h2>
        <p className="mut">{SITE.price ? `${SITE.price}. ` : ''}Version {SITE.version}, {FACTS.windows}.</p>
      </div>
      {files.length > 1 && (
        <fieldset className="convert-pick">
          <legend className="mut">Installer</legend>
          {files.map(f => (
            <label key={f.id} className={`choice ${pick === f.id ? 'on' : ''}`}>
              <input type="radio" name="installer" value={f.id} checked={pick === f.id} onChange={() => setPick(f.id)} />
              {f.label}
            </label>
          ))}
        </fieldset>
      )}
      <div className="convert-go">
        {chosen
          ? <a className="btn primary lg" href={chosen.href}>Download for Windows</a>
          : <Link className="btn primary lg" href="/signup/">Join the early access</Link>}
      </div>
    </section>
  )
}
