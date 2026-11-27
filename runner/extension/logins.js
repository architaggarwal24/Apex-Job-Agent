// runner/extension/logins.js
//
// What the extension copies: the job sites' cookies (the same list as runner/bridge.py
// LOGIN_DOMAINS - a test keeps them equal), grouped per site for the popup. Plain JS for Node tests.
export const SITES = [
  ['linkedin.com', 'LinkedIn'],
  ['naukri.com', 'Naukri'],
  ['indeed.com', 'Indeed'],
  ['indeed.co.in', 'Indeed India'],
  ['instahyre.com', 'Instahyre'],
  ['wellfound.com', 'Wellfound'],
  ['cutshort.io', 'Cutshort'],
  ['greenhouse.io', 'Greenhouse'],
  ['lever.co', 'Lever'],
  ['myworkdayjobs.com', 'Workday'],
  ['myworkday.com', 'Workday'],
  ['workday.com', 'Workday'],
  ['ashbyhq.com', 'Ashby'],
  ['smartrecruiters.com', 'SmartRecruiters'],
  ['icims.com', 'iCIMS'],
  ['jobvite.com', 'Jobvite'],
  ['workable.com', 'Workable'],
  ['successfactors.com', 'SuccessFactors'],
  ['taleo.net', 'Taleo'],
  ['oraclecloud.com', 'Oracle Cloud'],
  ['darwinbox.in', 'Darwinbox'],
  ['keka.com', 'Keka'],
  ['zohorecruit.com', 'Zoho Recruit'],
  ['zohorecruit.in', 'Zoho Recruit'],
]

export const BRIDGE = 'http://127.0.0.1:47821'

// The SITES entry a cookie domain belongs to ("www.linkedin.com", ".naukri.com"), or null.
export function siteOf(domain) {
  const d = String(domain || '').toLowerCase().replace(/^\./, '')
  for (const [site] of SITES) if (d === site || d.endsWith('.' + site)) return site
  return null
}

// {site: cookies[]} for the cookies that belong to a job site; anything else is left out.
export function bySite(cookies) {
  const out = {}
  for (const c of cookies || []) {
    const s = siteOf(c && c.domain)
    if (s) (out[s] = out[s] || []).push(c)
  }
  return out
}

// One row per product in the popup (Workday has three domains): [label, [sites], count].
export function rows(groups) {
  const byLabel = new Map()
  for (const [site, label] of SITES) {
    const r = byLabel.get(label) || [label, [], 0]
    r[1].push(site); r[2] += (groups[site] || []).length
    byLabel.set(label, r)
  }
  return [...byLabel.values()]
}

// Every cookie the browser has for the given sites (chrome.cookies / browser.cookies).
export async function collect(cookiesApi, sites) {
  const all = []
  for (const site of sites) all.push(...await cookiesApi.getAll({ domain: site }))
  const seen = new Set()
  return all.filter(c => { const k = `${c.domain}|${c.path}|${c.name}|${c.storeId || ''}`; if (seen.has(k)) return false; seen.add(k); return true })
}

export const browserName = ua => /Edg\//.test(ua) ? 'Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox'
  : /Brave/.test(ua) ? 'Brave' : /Chrome\//.test(ua) ? 'Chrome' : 'your browser'
