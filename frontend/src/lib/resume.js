// frontend/src/lib/resume.js
//
// Helpers for the structured resume (the shape is intelligence/resume_schema.py's).
//   newId(prefix)            an id for a new entry or bullet (the fact check lines bullets up by id)
//   sameResume(a, b)         deep equality, for "unsaved changes"
//   replaceLine(d, before, after)  the resume with one exact line (summary or a bullet) replaced;
//                            the same object when that line is not there any more
//   download(path, body)     POST, then save the file the response carries

let n = 0
export const newId = prefix => `${prefix}-${Date.now().toString(36)}${(n++).toString(36)}`

export const sameResume = (a, b) => JSON.stringify(a) === JSON.stringify(b)

export function replaceLine(d, before, after) {
  if (!d || !before) return d
  if (d.summary.includes(before)) return { ...d, summary: d.summary.replace(before, after) }
  for (const section of ['experience', 'projects']) {
    for (let i = 0; i < d[section].length; i++) {
      const e = d[section][i]
      const k = e.bullets.findIndex(b => b.text === before)
      if (k >= 0) {
        const bullets = e.bullets.map((b, j) => (j === k ? { ...b, text: after } : b))
        return { ...d, [section]: d[section].map((x, j) => (j === i ? { ...x, bullets } : x)) }
      }
      if (section === 'projects' && e.description === before) {
        return { ...d, projects: d.projects.map((x, j) => (j === i ? { ...x, description: after } : x)) }
      }
    }
  }
  return d
}

function filename(res, fallback) {
  const m = /filename="([^"]+)"/.exec(res.headers.get('content-disposition') || '')
  return m ? m[1] : fallback
}

export async function download(path, body, fallback = 'Resume') {
  const r = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                                body: JSON.stringify(body) })
  if (r.status === 401) { window.location.href = '/'; throw new Error('Not logged in') }
  if (!r.ok) {
    const j = await r.json().catch(() => ({}))
    throw new Error(typeof j.detail === 'string' ? j.detail : `Download failed (${r.status})`)
  }
  const url = URL.createObjectURL(await r.blob())
  const a = Object.assign(document.createElement('a'), { href: url, download: filename(r, fallback) })
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
