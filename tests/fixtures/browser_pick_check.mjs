// tests/fixtures/browser_pick_check.mjs
//
// Run by tests/test_runner_browsers.py under Node, next to a copy of frontend/src/lib/browserPick.js.
import { BROWSER_OPTIONS, customVerdict, installedSomewhere, notChromium, optionNote, reporting } from './browserPick.mjs'

const laptop = { id: 1, label: 'Laptop', active: true, online: true, browsers: { os: 'windows', found: ['chrome', 'edge'],
  default: { id: null, name: 'Firefox', drivable: false }, custom: { path: 'C:\\Apps\\odd.exe', verdict: 'unknown', reason: 'Could not tell' } } }
const desk = { id: 2, label: 'Desk', active: true, online: false, browsers: { os: 'macos', found: ['dia'],
  default: { id: 'dia', name: 'Dia', drivable: true }, custom: { path: '/Applications/Thorium.app', verdict: 'yes', reason: 'Chromium-based' } } }
const revoked = { id: 3, label: 'Old', active: false, online: false, browsers: { os: 'linux', found: ['brave'], default: null, custom: null } }
const silent = { id: 4, label: 'New', active: true, online: false, browsers: null }
const runners = reporting([laptop, desk, revoked, silent])
console.log(JSON.stringify({
  ids: BROWSER_OPTIONS.map(([k]) => k),
  runners: runners.map(r => r.label),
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
