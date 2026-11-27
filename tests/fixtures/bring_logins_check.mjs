// tests/fixtures/bring_logins_check.mjs
//
// Run by tests/test_runner_bridge.py under Node, next to a copy of runner/extension/logins.js.
import { browserName, bySite, collect, rows, siteOf, SITES } from './logins.mjs'

const cookies = [{ name: 'li_at', domain: '.linkedin.com', path: '/' }, { name: 'JSESSIONID', domain: 'www.linkedin.com', path: '/' },
  { name: 'nauk', domain: '.naukri.com', path: '/' }, { name: 'SID', domain: '.google.com', path: '/' }]
const groups = bySite(cookies)
const fake = { getAll: async ({ domain }) => domain === 'linkedin.com' || domain === 'indeed.com'
  ? [{ name: 'a', domain: '.linkedin.com', path: '/' }, { name: 'b', domain: '.linkedin.com', path: '/' }].slice(0, domain === 'indeed.com' ? 1 : 2) : [] }
const collected = await collect(fake, ['linkedin.com', 'indeed.com'])
console.log(JSON.stringify({
  sites: SITES.map(([s]) => s),
  site: [siteOf('www.linkedin.com'), siteOf('.acme.wd1.myworkdayjobs.com'), siteOf('evillinkedin.com'), siteOf('google.com')],
  groups: Object.fromEntries(Object.entries(groups).map(([k, v]) => [k, v.length])),
  workday: rows(groups).find(r => r[0] === 'Workday'),
  collected: collected.length,
  names: ['Mozilla/5.0 Chrome/130 Safari/537 Edg/130', 'Chrome/130 OPR/115', 'Gecko/20100101 Firefox/131', 'Chrome/130 Safari/537'].map(browserName),
}))
