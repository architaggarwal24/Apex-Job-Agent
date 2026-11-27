// runner/extension/popup.js
//
// The popup: is a runner here (GET /apex/ping)? pair once with its code (POST /apex/pair,
// the key is kept in this extension's storage), then copy the job sites' cookies to it
// (POST /apex/logins). Talks only to 127.0.0.1.
import { BRIDGE, browserName, bySite, collect, rows, SITES } from './logins.js'

const api = globalThis.browser || globalThis.chrome
const $ = id => document.getElementById(id)
const show = id => { for (const s of ['no-runner', 'pair', 'copy']) $(s).hidden = s !== id }

async function call(path, body, key) {
  const r = await fetch(BRIDGE + path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json', ...(key ? { 'X-Apex-Key': key } : {}) }, body: JSON.stringify(body) })
  return { status: r.status, body: await r.json().catch(() => ({})) }
}

const getKey = async () => (await api.storage.local.get('apexKey')).apexKey || ''

async function start() {
  let ping
  try { ping = await call('/apex/ping') } catch { return show('no-runner') }
  if (ping.status !== 200) return show('no-runner')
  if (!ping.body.paired || !(await getKey())) return show('pair')
  await listSites()
  show('copy')
}

let groups = {}
async function listSites() {
  groups = bySite(await collect(api.cookies, SITES.map(([s]) => s)))
  const ul = $('sites'); ul.textContent = ''
  for (const [label, sites, n] of rows(groups)) {
    const li = document.createElement('li'); if (!n) li.className = 'none'
    const box = document.createElement('input'); box.type = 'checkbox'; box.checked = n > 0; box.disabled = !n; box.dataset.sites = sites.join(',')
    const name = document.createElement('span'); name.textContent = label
    const count = document.createElement('small'); count.textContent = n ? 'logged in' : 'not logged in here'
    li.append(box, name, count); ul.append(li)
  }
}

$('retry').onclick = start
$('pair-form').onsubmit = async e => {
  e.preventDefault(); $('pair-err').textContent = ''
  const r = await call('/apex/pair', { code: $('code').value.replace(/\s/g, '') }).catch(() => null)
  if (!r) return show('no-runner')
  if (r.status !== 200 || !r.body.key) { $('pair-err').textContent = r.body.error || 'That code did not work'; return }
  await api.storage.local.set({ apexKey: r.body.key })
  start()
}
$('go').onclick = async () => {
  $('done').textContent = ''; $('copy-err').textContent = ''
  const sites = [...document.querySelectorAll('#sites input:checked')].flatMap(b => b.dataset.sites.split(','))
  const cookies = sites.flatMap(s => groups[s] || [])
  if (!cookies.length) { $('copy-err').textContent = 'Log in to a job site in this browser first.'; return }
  $('go').disabled = true
  const r = await call('/apex/logins', { cookies, from: browserName(navigator.userAgent) }, await getKey()).catch(() => null)
  $('go').disabled = false
  if (!r) return show('no-runner')
  if (r.status === 401) { await api.storage.local.remove('apexKey'); return show('pair') }
  if (r.status !== 200) { $('copy-err').textContent = r.body.error || 'The runner did not take them'; return }
  $('done').textContent = `Copied your logins for ${r.body.sites.join(', ')}. The Apex browser has them within half a minute.`
}

start()
