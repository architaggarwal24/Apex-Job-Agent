// frontend/src/lib/browserPick.js
//
// The browser picker's words (Settings → Applying → Where it runs), from what each runner
// reported about its computer (GET /api/settings/runner-tokens → tokens[].browsers, the shape
// of applier/browser_choice.clean_report). Plain JS for Node tests.
export const BROWSER_OPTIONS = [
  ['default', 'Default browser'], ['chrome', 'Google Chrome'], ['edge', 'Microsoft Edge'], ['opera', 'Opera'],
  ['brave', 'Brave'], ['dia', 'Dia'], ['comet', 'Comet'], ['custom', 'Add your browser'],
]
const LABEL = Object.fromEntries(BROWSER_OPTIONS)

// The same names applier/browser_choice.py NOT_CHROMIUM knows.
const NOT_CHROMIUM = { firefox: 'Firefox', safari: 'Safari', librewolf: 'LibreWolf', waterfox: 'Waterfox', floorp: 'Floorp',
  zen: 'Zen', tor: 'Tor Browser', mullvad: 'Mullvad Browser', palemoon: 'Pale Moon', seamonkey: 'SeaMonkey', orion: 'Orion' }

export function notChromium(text) {
  const words = String(text || '').toLowerCase().replace('pale moon', 'palemoon').match(/[a-z]+/g) || []
  for (const w of words) if (NOT_CHROMIUM[w]) return NOT_CHROMIUM[w]
  return null
}

export const explainNotChromium = name =>
  `${name} is not Chromium-based, so the agent cannot drive it. Pick Chrome, Edge, Opera, Brave, Dia or Comet.`

// The runners that have reported, newest token first: [{label, online, report}].
export const reporting = tokens => (tokens || []).filter(t => t.active && t.browsers).map(t => ({ label: t.label, online: t.online, report: t.browsers })).reverse()

const list = labels => labels.length <= 2 ? labels.join(' and ') : `${labels.slice(0, -1).join(', ')} and ${labels.at(-1)}`

// One line under an option: where it is installed, or why it would not be used.
export function optionNote(id, runners) {
  if (!runners.length) return id === 'custom' ? 'Any Chromium-based browser, by its program file' : ''
  if (id === 'custom') return 'Any Chromium-based browser, by its program file'
  if (id === 'default') {
    return runners.map(({ label, report }) => {
      const d = report.default
      if (!d) return `${label}: could not tell`
      if (d.drivable) return `${label}: ${d.name}`
      const alt = report.found[0]
      return `${label}: ${d.name} — can't be driven, so ${alt ? LABEL[alt] : 'the built-in Chromium'} is used`
    }).join(' · ')
  }
  const on = runners.filter(r => r.report.found.includes(id)).map(r => r.label)
  return on.length ? `Installed on ${list(on)}` : `Not found on ${list(runners.map(r => r.label))}`
}

export const installedSomewhere = (id, runners) => id === 'default' || id === 'custom' || !runners.length || runners.some(r => r.report.found.includes(id))

// What is known about the program typed under "Add your browser": {kind: ok|bad|unknown|pending|empty, text}.
export function customVerdict(path, savedPath, runners) {
  const p = String(path || '').trim().replace(/^"|"$/g, '')
  if (!p) return { kind: 'empty', text: 'Paste the path of the browser program, e.g. C:\\Apps\\Thorium\\thorium.exe or /Applications/Thorium.app' }
  const named = notChromium(p)
  if (named) return { kind: 'bad', text: explainNotChromium(named) }
  if (p !== String(savedPath || '').trim()) return { kind: 'pending', text: 'Save, and your runner checks it within half a minute.' }
  const seen = runners.map(r => ({ label: r.label, c: r.report.custom })).filter(x => x.c && x.c.path === p)
  if (!seen.length) return { kind: 'pending', text: runners.length ? 'Your runner checks it within half a minute.' : 'Start the runner to check it.' }
  const bad = seen.find(x => x.c.verdict === 'no')
  if (bad) return { kind: 'bad', text: `${bad.label}: ${bad.c.reason}` }
  const ok = seen.find(x => x.c.verdict === 'yes')
  if (ok) return { kind: 'ok', text: `${ok.label}: Chromium-based — ready` }
  return { kind: 'unknown', text: `${seen[0].label}: ${seen[0].c.reason}` }
}
