// tests/fixtures/browser_pick_check.mjs
//
// Run by tests/test_runner_browsers.py under Node, next to a copy of frontend/src/lib/browserPick.js.
import { BROWSER_OPTIONS, customVerdict, installedSomewhere, notChromium, optionNote } from './browserPick.mjs'

const laptop = { id: 1, label: 'Laptop', active: true, online: true, browsers: { os: 'windows', found: ['chrome', 'edge'],
  default: { id: null, name: 'Firefox', drivable: false }, custom: { path: 'C:\\Apps\\odd.exe', verdict: 'unknown', reason: 'Could not tell' } } }
const desk = { id: 2, label: 'Desk', active: true, online: false, browsers: { os: 'macos', found: ['dia'],
  default: { id: 'dia', name: 'Dia', drivable: true }, custom: { path: '/Applications/Thorium.app', verdict: 'yes', reason: 'Chromium-based' } } }
// the shape AutomationTab builds from GET /api/settings/browser (several here, to check the wording)
const runners = [desk, laptop].map(t => ({ label: t.label, online: t.online, report: t.browsers }))
console.log(JSON.stringify({
  ids: BROWSER_OPTIONS.map(([k]) => k),
  none: [optionNote('chrome', []), optionNote('custom', []), installedSomewhere('brave', [])],
  chrome: optionNote('chrome', runners), brave: optionNote('brave', runners), dia: optionNote('dia', runners),
  def: optionNote('default', runners),
  installed: ['chrome', 'brave', 'default', 'custom'].map(id => installedSomewhere(id, runners)),
  not: [notChromium('C:\\Program Files\\Mozilla Firefox\\firefox.exe'), notChromium('C:\\Users\\citizen\\thorium.exe'), notChromium('/Applications/Pale Moon.app')],
  v: {
    empty: customVerdict('  ', '', runners).kind,
    ff: customVerdict('"C:\\Tools\\firefox.exe"', '', runners),
    unsaved: customVerdict('C:\\Apps\\new.exe', 'C:\\Apps\\odd.exe', runners).kind,
    unknown: customVerdict('C:\\Apps\\odd.exe', 'C:\\Apps\\odd.exe', runners),
    ok: customVerdict('/Applications/Thorium.app', '/Applications/Thorium.app', runners),
    unseen: customVerdict('/opt/x', '/opt/x', runners).text, norunner: customVerdict('/opt/x', '/opt/x', []).text,
  },
}))
