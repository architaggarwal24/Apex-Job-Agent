// frontend/src/app/resume/page.jsx
//
// Resume: the one resume Apex tailors for every application (from ResumeAI, the same
// author's resume builder). Edit it section by section, pick a design and see it as it
// will print, download it (PDF, Word, LaTeX), have it reviewed, go back to an earlier
// version. Each application gets its own copy, rewritten for the job and fact-checked
// against this one by code (see Review, "Resume for this job").
//
//   GET  /api/resume            PUT /api/resume {data, template}
//   POST /api/resume/import     {source: resume | profile | text, text}
//   POST /api/resume/preview    {data, template} -> {html}  (shown in a sandboxed iframe)
//   POST /api/resume/export     {data, template, format} -> the file
//   POST /api/resume/check      {data} -> the review
//   POST /api/resume/versions/{v}/restore
//   POST /api/settings          tailor_resume, resume_page_size
//
// Edits are kept until Save. Downloads and the review use what is on screen, saved or not.
'use client'
import { Suspense, useCallback, useEffect, useId, useState } from 'react'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { ArrowDown, ArrowUp, Download, FileText, Plus, RotateCcw, ShieldCheck, Sparkles, Trash2 } from '@/components/icons'
import { api, send } from '@/lib/api'
import { OWNER_ONLY, useMe } from '@/lib/me'
import { SkeletonCard } from '@/components/layout/Skeleton'
import { download, newId, replaceLine, sameResume } from '@/lib/resume'
import Preview from '@/components/resume/Preview'
import FitRing from '@/components/ui/FitRing'
import SaveDock from '@/components/ui/SaveDock'
import Toast from '@/components/ui/Toast'

// Preview is a tab only where the window is too narrow to show it beside the editor.
const TABS = [['edit', 'Edit'], ['review', 'Review'], ['versions', 'Versions'], ['preview', 'Preview']]
const VERDICT = { strong_yes: 'Strong yes', yes: 'Yes', maybe: 'Maybe', no: 'No' }
const when = iso => { try { return new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) } catch { return iso } }

// ── small editing parts ──────────────────────────────────────────────

function Text({ label, value, onChange, area = false, placeholder = '', rows = 3 }) {
  const id = useId()
  return (
    <div className="fg">
      <label htmlFor={id}>{label}</label>
      {area
        ? <textarea id={id} className="in" rows={rows} value={value} placeholder={placeholder} onChange={e => onChange(e.target.value)} />
        : <input id={id} className="in" value={value} placeholder={placeholder} onChange={e => onChange(e.target.value)} />}
    </div>
  )
}

function Bullets({ items, onChange, what }) {
  const set = (i, text) => onChange(items.map((b, k) => (k === i ? { ...b, text } : b)))
  const move = (i, d) => { const n = [...items]; [n[i], n[i + d]] = [n[i + d], n[i]]; onChange(n) }
  return (
    <div className="rs-bullets">
      {items.map((b, i) => (
        <div className="rs-bullet" key={b.id}>
          <span className="rs-dot" aria-hidden="true">•</span>
          <textarea className="in" rows={2} value={b.text} aria-label={`${what} bullet ${i + 1}`} onChange={e => set(i, e.target.value)} />
          <div className="rs-tools">
            <button className="btn ghost sm" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Move up"><ArrowUp className="ic" /></button>
            <button className="btn ghost sm" disabled={i === items.length - 1} onClick={() => move(i, 1)} aria-label="Move down"><ArrowDown className="ic" /></button>
            <button className="btn ghost sm" onClick={() => onChange(items.filter((_, k) => k !== i))} aria-label="Remove bullet"><Trash2 className="ic" /></button>
          </div>
        </div>))}
      <button className="link-btn" onClick={() => onChange([...items, { id: newId('b'), text: '' }])}><Plus className="ic" aria-hidden="true" />Add a bullet</button>
    </div>
  )
}

function Entries({ id, title, items, onChange, make, render, label }) {
  const set = (i, patch) => onChange(items.map((e, k) => (k === i ? { ...e, ...patch } : e)))
  const move = (i, d) => { const n = [...items]; [n[i], n[i + d]] = [n[i + d], n[i]]; onChange(n) }
  return (
    <section className="sec rs-sec" id={id}>
      <div className="row"><h2>{title}</h2><span className="spacer" />
        <button className="btn sm" onClick={() => onChange([...items, make()])}><Plus className="ic" />Add</button></div>
      {!items.length && <p className="calm">None yet.</p>}
      {items.map((e, i) => (
        <div className="rs-entry" key={e.id || i}>
          <div className="row rs-entry-head"><b>{label(e) || 'New entry'}</b><span className="spacer" />
            <button className="btn ghost sm" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Move up"><ArrowUp className="ic" /></button>
            <button className="btn ghost sm" disabled={i === items.length - 1} onClick={() => move(i, 1)} aria-label="Move down"><ArrowDown className="ic" /></button>
            <button className="btn ghost sm" onClick={() => { if (confirm(`Remove ${label(e) || 'this entry'}?`)) onChange(items.filter((_, k) => k !== i)) }} aria-label="Remove"><Trash2 className="ic" /></button>
          </div>
          {render(e, patch => set(i, patch))}
        </div>))}
    </section>
  )
}

const csv = list => (list || []).join(', ')
const uncsv = text => text.split(',').map(s => s.trim()).filter(Boolean)

function Editor({ d, set }) {
  const up = patch => set({ ...d, ...patch })
  return (
    <>
      <section className="sec rs-sec" id="rs-contact">
        <h2>Contact</h2>
        <div className="grid2">
          <Text label="Name" value={d.name} onChange={v => up({ name: v })} />
          <Text label="Email" value={d.email} onChange={v => up({ email: v })} />
          <Text label="Phone" value={d.phone} onChange={v => up({ phone: v })} />
          <Text label="Location" value={d.location} onChange={v => up({ location: v })} placeholder="City, Country" />
          <Text label="LinkedIn" value={d.linkedin} onChange={v => up({ linkedin: v })} placeholder="linkedin.com/in/you" />
          <Text label="GitHub" value={d.github} onChange={v => up({ github: v })} placeholder="github.com/you" />
          <Text label="Website" value={d.website} onChange={v => up({ website: v })} />
        </div>
      </section>
      <section className="sec rs-sec" id="rs-summary">
        <h2>Summary</h2>
        <Text label="Two to four sentences about you" area rows={4} value={d.summary} onChange={v => up({ summary: v })} />
      </section>
      <Entries id="rs-experience" title="Experience" items={d.experience} onChange={v => up({ experience: v })} label={e => [e.title, e.company].filter(Boolean).join(', ')}
        make={() => ({ id: newId('exp'), company: '', title: '', location: '', dates: '', bullets: [] })}
        render={(e, patch) => (<>
          <div className="grid2">
            <Text label="Title" value={e.title} onChange={v => patch({ title: v })} />
            <Text label="Company" value={e.company} onChange={v => patch({ company: v })} />
            <Text label="Location" value={e.location} onChange={v => patch({ location: v })} />
            <Text label="Dates" value={e.dates} onChange={v => patch({ dates: v })} placeholder="Jan 2022 - Present" />
          </div>
          <Bullets what={e.title || 'Experience'} items={e.bullets} onChange={v => patch({ bullets: v })} />
        </>)} />
      <Entries id="rs-projects" title="Projects" items={d.projects} onChange={v => up({ projects: v })} label={p => p.name}
        make={() => ({ id: newId('proj'), name: '', description: '', tech: '', bullets: [] })}
        render={(p, patch) => (<>
          <div className="grid2">
            <Text label="Name" value={p.name} onChange={v => patch({ name: v })} />
            <Text label="Built with" value={p.tech} onChange={v => patch({ tech: v })} placeholder="Python, FastAPI" />
          </div>
          <Text label="What it is" value={p.description} onChange={v => patch({ description: v })} />
          <Bullets what={p.name || 'Project'} items={p.bullets} onChange={v => patch({ bullets: v })} />
        </>)} />
      <Entries id="rs-education" title="Education" items={d.education} onChange={v => up({ education: v })} label={e => e.institution}
        make={() => ({ id: newId('edu'), institution: '', degree: '', field: '', dates: '', gpa: '', notes: '' })}
        render={(e, patch) => (<div className="grid2">
          <Text label="Institution" value={e.institution} onChange={v => patch({ institution: v })} />
          <Text label="Degree" value={e.degree} onChange={v => patch({ degree: v })} />
          <Text label="Field" value={e.field} onChange={v => patch({ field: v })} />
          <Text label="Dates" value={e.dates} onChange={v => patch({ dates: v })} />
          <Text label="GPA / score" value={e.gpa} onChange={v => patch({ gpa: v })} />
          <Text label="Notes" value={e.notes} onChange={v => patch({ notes: v })} />
        </div>)} />
      <section className="sec rs-sec" id="rs-skills">
        <div className="row"><h2>Skills</h2><span className="spacer" />
          <button className="btn sm" onClick={() => up({ skills: { categories: [...d.skills.categories, { name: '', items: [] }] } })}><Plus className="ic" />Add a group</button></div>
        {d.skills.categories.map((c, i) => {
          const setCat = patch => up({ skills: { categories: d.skills.categories.map((x, k) => (k === i ? { ...x, ...patch } : x)) } })
          return (
            <div className="rs-skill" key={i}>
              <input className="in" value={c.name} placeholder="Group, e.g. Languages" aria-label="Skill group" onChange={e => setCat({ name: e.target.value })} />
              <input className="in" defaultValue={csv(c.items)} key={csv(c.items)} placeholder="Python, SQL, Go" aria-label={`${c.name || 'Skill'} items, comma separated`}
                onBlur={e => setCat({ items: uncsv(e.target.value) })} />
              <button className="btn ghost sm" onClick={() => up({ skills: { categories: d.skills.categories.filter((_, k) => k !== i) } })} aria-label="Remove group"><Trash2 className="ic" /></button>
            </div>)
        })}
        <p className="hint">Separate skills with commas. Tailoring can reorder and leave out skills for a job, but never adds one you do not list here.</p>
      </section>
      <section className="sec rs-sec" id="rs-more">
        <div className="row"><h2>Certifications and more</h2><span className="spacer" />
          <button className="btn sm" onClick={() => up({ certifications: [...d.certifications, { name: '', issuer: '', date: '' }] })}><Plus className="ic" />Add</button></div>
        {d.certifications.map((c, i) => {
          const setC = patch => up({ certifications: d.certifications.map((x, k) => (k === i ? { ...x, ...patch } : x)) })
          return (
            <div className="rs-cert" key={i}>
              <input className="in" value={c.name} placeholder="Certification" aria-label="Certification" onChange={e => setC({ name: e.target.value })} />
              <input className="in" value={c.issuer} placeholder="Issuer" aria-label="Issuer" onChange={e => setC({ issuer: e.target.value })} />
              <input className="in" value={c.date} placeholder="Year" aria-label="Year" onChange={e => setC({ date: e.target.value })} />
              <button className="btn ghost sm" onClick={() => up({ certifications: d.certifications.filter((_, k) => k !== i) })} aria-label="Remove"><Trash2 className="ic" /></button>
            </div>)
        })}
        <div className="grid2" style={{ marginTop: '.75rem' }}>
          <div className="fg"><label htmlFor="rs-awards">Awards (comma separated)</label>
            <input id="rs-awards" className="in" defaultValue={csv(d.awards)} key={`aw-${csv(d.awards)}`} onBlur={e => up({ awards: uncsv(e.target.value) })} /></div>
          <div className="fg"><label htmlFor="rs-langs">Languages (comma separated)</label>
            <input id="rs-langs" className="in" defaultValue={csv(d.languages)} key={`lg-${csv(d.languages)}`} onBlur={e => up({ languages: uncsv(e.target.value) })} /></div>
        </div>
      </section>
    </>
  )
}

// The sections as a list beside the editor: click to go there, and it shows where you are.
const PARTS = [['contact', 'Contact'], ['summary', 'Summary'], ['experience', 'Experience'], ['projects', 'Projects'], ['education', 'Education'], ['skills', 'Skills'], ['more', 'Certifications and more']]
function Outline({ d }) {
  const [at, setAt] = useState('contact')
  useEffect(() => {
    const see = new IntersectionObserver(es => { const e = es.find(x => x.isIntersecting); if (e) setAt(e.target.id.slice(3)) }, { rootMargin: '-15% 0px -70% 0px' })
    PARTS.forEach(([k]) => { const el = document.getElementById(`rs-${k}`); if (el) see.observe(el) })
    return () => see.disconnect()
  }, [])
  const n = { experience: d.experience.length, projects: d.projects.length, education: d.education.length, skills: d.skills.categories.reduce((x, c) => x + c.items.length, 0) }
  const go = k => { setAt(k); document.getElementById(`rs-${k}`)?.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }) }
  return (
    <nav className="outline" aria-label="Resume sections">
      {PARTS.map(([k, l]) => <button key={k} className={`set-link ${at === k ? 'on' : ''}`} aria-current={at === k || undefined} onClick={() => go(k)}>{l}{n[k] !== undefined && <span className="n">{n[k]}</span>}</button>)}
    </nav>
  )
}

// ── the review ───────────────────────────────────────────────────────

function ReviewTab({ d, owner, flash, apply }) {
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true)
    try { setRes(await send('/api/resume/check', 'POST', { data: d })) } catch (e) { flash(false, e.message) }
    setBusy(false)
  }
  return (
    <>
      <section className="sec rs-sec">
        <div className="row"><h2>How it reads</h2><span className="spacer" />
          <button className="btn primary" disabled={!owner || busy} title={owner ? '' : OWNER_ONLY} onClick={run}>
            {busy ? <span className="sp" /> : <ShieldCheck className="ic" />}{busy ? 'Reading it' : res ? 'Review again' : 'Review my resume'}</button></div>
        <p className="m">An applicant tracking system, a recruiter and a hiring manager read it, section by section. Fixes only reword what you wrote; apply one and it is in your edits, unsaved.</p>
      </section>
      {res && <>
        <section className="sec rs-sec">
          <div className="rs-score">
            <FitRing size="md" score={res.score} label={`Score ${res.score} of 100`} />
            <div>
              <div className="row"><span className={`badge rs-v-${res.verdict.verdict}`}>{VERDICT[res.verdict.verdict]}</span><b>{res.verdict.headline}</b></div>
              {!!res.verdict.strengths.length && <p className="m">Strong: {res.verdict.strengths.join(', ')}</p>}
              {!!res.verdict.gaps.length && <p className="m">Gaps: {res.verdict.gaps.join(', ')}</p>}
            </div>
          </div>
          <div className="rs-sections">
            {Object.entries(res.sections).map(([k, s]) => (
              <div className="rs-srow" key={k}>
                <span className="rs-sname">{k[0].toUpperCase() + k.slice(1)}</span>
                <span className="rs-bar" aria-hidden="true"><i className={s.strength} style={{ transform: `scaleX(${s.score / 100})` }} /></span>
                <span className="rs-sval">{s.score}</span>
                <div className="rs-why m">{s.reasons.join(' ')}</div>
              </div>))}
          </div>
        </section>
        {!!res.top_fixes.length && <section className="sec rs-sec">
          <h2>Top fixes</h2>
          {res.top_fixes.map((f, i) => (
            <div className="rs-fix" key={i}>
              <div className="row"><span className={`badge rs-imp-${f.impact}`}>{f.impact}</span><span className="m">{f.section}</span><span className="m">{f.problem}</span></div>
              {f.before && <div className="rs-before">{f.before}</div>}
              <div className="rs-after">{f.after}</div>
              {f.before && <button className="btn sm" onClick={() => apply(f.before, f.after)}>Use this wording</button>}
            </div>))}
        </section>}
        {(!!res.missing_keywords.length || !!res.buzzwords.length) && <section className="sec rs-sec">
          {!!res.missing_keywords.length && <><h2>Often asked for, not in your resume</h2>
            <div className="mchips">{res.missing_keywords.map(k => <span key={k} className="mchip">{k}</span>)}</div>
            <p className="hint">Only add one if it is true of you. Tailoring never adds it for you.</p></>}
          {!!res.buzzwords.length && <><h2 style={{ marginTop: '1rem' }}>Filler to cut</h2>
            <div className="mchips">{res.buzzwords.map(k => <span key={k} className="mchip">“{k}”</span>)}</div></>}
        </section>}
      </>}
    </>
  )
}

// ── the page ─────────────────────────────────────────────────────────

function Start({ owner, onImported, flash }) {
  const [busy, setBusy] = useState('')
  const [text, setText] = useState('')
  const go = async (source) => {
    setBusy(source)
    try { await send('/api/resume/import', 'POST', { source, text }); flash(true, 'Your resume is ready to edit'); onImported() }
    catch (e) { flash(false, e.message) }
    setBusy('')
  }
  return (
    <section className="rs-start">
      <h2>Build your resume once</h2>
      <p>Apex keeps one copy of your resume. For every application it rewrites a copy for that job, checks it against
        this one so it never claims anything you did not write, prints it in your design and uploads it.</p>
      <div className="row">
        <button className="btn primary" disabled={!owner || !!busy} title={owner ? '' : OWNER_ONLY} onClick={() => go('resume')}>
          {busy === 'resume' ? <span className="sp" /> : <Sparkles className="ic" />}{busy === 'resume' ? 'Reading your resume' : 'Read it from my resume file'}</button>
        <button className="btn" disabled={!owner || !!busy} onClick={() => go('profile')}>Start from my profile</button>
      </div>
      <details className="rs-paste">
        <summary>Or paste the text of your resume</summary>
        <textarea className="in" rows={8} value={text} onChange={e => setText(e.target.value)} placeholder="Paste your resume here…" />
        <button className="btn" disabled={!owner || !!busy || !text.trim()} onClick={() => go('text')}>
          {busy === 'text' ? <span className="sp" /> : null}Read this text</button>
      </details>
    </section>
  )
}

function ResumePage() {
  const me = useMe()
  const owner = !!me?.owner
  const router = useRouter(), pathname = usePathname(), params = useSearchParams()
  const tab = TABS.some(([k]) => k === params.get('t')) ? params.get('t') : 'edit'
  const setTab = t => router.replace(`${pathname}?t=${t}`, { scroll: false })

  const [info, setInfo] = useState(undefined)
  const [d, setD] = useState(null)
  const [template, setTemplate] = useState('classic')
  const [html, setHtml] = useState('')
  const [saving, setSaving] = useState(false)
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState(null)
  const flash = (ok, text) => setMsg({ ok, text })
  useEffect(() => { if (!msg) return undefined; const t = setTimeout(() => setMsg(null), 6000); return () => clearTimeout(t) }, [msg])

  const load = useCallback(() => api('/api/resume').then(r => {
    setInfo(r)
    if (r.resume) { setD(r.resume.data); setTemplate(r.resume.template) } else { setD(null) }
  }).catch(e => { setInfo(null); flash(false, e.message) }), [])
  useEffect(() => { load() }, [load])

  const saved = info?.resume
  const dirty = !!d && !!saved && (!sameResume(d, saved.data) || template !== saved.template)
  useEffect(() => {
    if (!dirty) return undefined
    const warn = e => { e.preventDefault(); e.returnValue = '' }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  // The preview follows the edits, a moment after you stop typing.
  useEffect(() => {
    if (!d) return undefined
    const t = setTimeout(() => {
      send('/api/resume/preview', 'POST', { data: d, template }).then(r => setHtml(r.html)).catch(() => {})
    }, 350)
    return () => clearTimeout(t)
  }, [d, template])

  const save = async () => {
    setSaving(true)
    try { const r = await send('/api/resume', 'PUT', { data: d, template, label: 'Saved' }); flash(true, `Saved as version ${r.version}`); await load() }
    catch (e) { flash(false, e.message) }
    setSaving(false)
  }
  const get = async fmt => {
    setBusy(fmt)
    try { await download('/api/resume/export', { data: d, template, format: fmt }) } catch (e) { flash(false, e.message) }
    setBusy('')
  }
  const setting = async (key, value, ok) => {
    try { await send('/api/settings', 'POST', { [key]: value }); flash(true, ok); load() } catch (e) { flash(false, e.message) }
  }
  const restore = async v => {
    if (dirty && !confirm('Discard your unsaved edits and restore this version?')) return
    try { const r = await send(`/api/resume/versions/${v}/restore`, 'POST'); flash(true, `Restored as version ${r.version}`); load() } catch (e) { flash(false, e.message) }
  }
  const applyFix = (before, after) => {
    const next = replaceLine(d, before, after)
    if (next === d) { flash(false, 'That line has changed since the review. Edit it by hand.'); return }
    setD(next); flash(true, 'Put in your edits. Save to keep it.')
  }

  const templates = info?.templates || []
  const page = info?.settings?.page_size || 'A4'
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Resume</h1>
          <p className="sub">{saved ? `Version ${saved.version}, saved ${when(saved.created_at || info.versions?.[0]?.created_at)}. ` : ''}Every application gets its own copy, checked against this one.</p>
        </div>
        {d && <div className="row">
          <button className="btn" disabled={!!busy} onClick={() => get('pdf')}>{busy === 'pdf' ? <span className="sp" /> : <Download className="ic" />}PDF</button>
          <button className="btn" disabled={!!busy} onClick={() => get('docx')}>{busy === 'docx' ? <span className="sp" /> : null}Word</button>
          <button className="btn" disabled={!!busy} onClick={() => get('tex')}>{busy === 'tex' ? <span className="sp" /> : null}LaTeX</button>
        </div>}
      </div>
      <Toast msg={msg} />
      {info === undefined && <SkeletonCard />}
      {info && !saved && <Start owner={owner} onImported={load} flash={flash} />}
      {info && saved && d && (
        <div className={`rs-layout ${tab === 'edit' || tab === 'preview' ? 'with-outline' : ''}`} data-tab={tab}>
          {(tab === 'edit' || tab === 'preview') && <Outline d={d} />}
          <div className="rs-main">
            <nav className="tabs" role="tablist" aria-label="Resume">
              {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={`tab ${tab === k ? 'on' : ''} ${k === 'preview' ? 'narrow' : ''}`} onClick={() => setTab(k)}>{l}</button>)}
            </nav>
            {(tab === 'edit' || tab === 'preview') && <div className="rs-ed"><Editor d={d} set={setD} /></div>}
            {tab === 'review' && <ReviewTab d={d} owner={owner} flash={flash} apply={applyFix} />}
            {tab === 'versions' && <section className="sec rs-sec">
              <h2>Versions</h2>
              <p className="m">Every save is kept (the last 50). Restoring makes it the newest version; nothing is lost.</p>
              <ul className="rs-versions">{info.versions.map(v => (
                <li key={v.version} className="row">
                  <b>Version {v.version}</b><span>{v.label || 'Saved'}</span><span className="m">{when(v.created_at)}</span><span className="spacer" />
                  {v.version === saved.version ? <span className="m">In use</span>
                    : <button className="btn sm" onClick={() => restore(v.version)}><RotateCcw className="ic" />Restore</button>}
                </li>))}</ul>
            </section>}
          </div>
          <aside className="rs-side">
            <div className="rs-designs" role="radiogroup" aria-label="Design">
              {templates.map(t => (
                <button key={t.id} role="radio" aria-checked={template === t.id} className={`rs-design ${template === t.id ? 'on' : ''}`} onClick={() => setTemplate(t.id)} title={t.description}>
                  <i style={{ background: t.accent }} />{t.name}{!t.ats_safe && <small>two columns</small>}</button>))}
            </div>
            <p className="hint">{templates.find(t => t.id === template)?.description}</p>
            <Preview html={html} />
            <div className="rs-opts">
              <label className="setting-row">
                <span className="what"><b>Tailor my resume for each application</b>
                  <span className="m"> A copy rewritten for the job and fact-checked against this one is uploaded instead of your resume file. You see every change in Review.</span></span>
                <button role="switch" aria-checked={!!info.settings.tailor_resume} className={`toggle-sw ${info.settings.tailor_resume ? 'on' : ''}`} disabled={!owner}
                  title={owner ? '' : OWNER_ONLY}
                  onClick={() => setting('tailor_resume', info.settings.tailor_resume ? 'false' : 'true', info.settings.tailor_resume ? 'Tailoring is off' : 'Tailoring is on')}><i /></button>
              </label>
              <div className="setting-row"><span className="what"><b>Page size</b></span>
                <div className="pills" role="radiogroup" aria-label="Page size">{['A4', 'Letter'].map(p => (
                  <button key={p} role="radio" aria-checked={page === p} className={`pill ${page === p ? 'on' : ''}`} disabled={!owner}
                    onClick={() => page !== p && setting('resume_page_size', p, `Page size: ${p}`)}>{p}</button>))}</div>
              </div>
            </div>
          </aside>
        </div>)}
      <SaveDock show={dirty || saving}>
        <span className="m">Unsaved changes</span>
        <button className="btn" disabled={saving} onClick={() => { setD(saved.data); setTemplate(saved.template) }}>Discard</button>
        <button className="btn primary" disabled={saving || !dirty} onClick={save}>{saving ? 'Saving' : 'Save'}</button>
      </SaveDock>
    </>
  )
}

// useSearchParams needs a Suspense boundary in a static export.
export default function Resume() {
  return <Suspense fallback={null}><ResumePage /></Suspense>
}

