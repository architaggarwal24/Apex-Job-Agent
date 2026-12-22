// frontend/src/lib/sound.js
//
// The app's few sounds, made on the spot with Web Audio (no files, nothing to license).
//   play('key')   a decision key went down        play('call')  an application waits for you
//   play('sent')  you approved                    play('no')    the server refused
// Browsers allow sound only after a click or key press, so the audio engine is created on
// the first one. The Settings switch (prefs.sound) turns everything off: setSound().
// NOTES is data so the shape of every cue can be read - and tested - without a speaker.

// [frequency Hz, start s, length s, loudness 0-1, wave]
export const NOTES = {
  key:  [[1900, 0, 0.03, 0.05, 'triangle']],
  call: [[659.25, 0, 0.22, 0.07, 'sine'], [493.88, 0.13, 0.34, 0.07, 'sine']],
  sent: [[587.33, 0, 0.16, 0.08, 'sine'], [880, 0.1, 0.42, 0.08, 'sine']],
  no:   [[196, 0, 0.18, 0.09, 'triangle']],
}
const GAP_MS = 120

let on = true
let ctx = null
let last = 0

export function setSound(value) { on = value !== 'off' }

export function unlock() {
  if (ctx || typeof window === 'undefined') return
  const Ctx = window.AudioContext || window.webkitAudioContext
  if (Ctx) try { ctx = new Ctx() } catch { ctx = null }
}

export function play(name) {
  if (!on || !ctx || !NOTES[name]) return
  const now = Date.now()
  if (now - last < GAP_MS && name === 'key') return      // never let ticks pile up on a real cue
  last = now
  try {
    if (ctx.state === 'suspended') ctx.resume()
    for (const [hz, at, len, loud, wave] of NOTES[name]) {
      const t = ctx.currentTime + at
      const osc = ctx.createOscillator(), gain = ctx.createGain()
      osc.type = wave; osc.frequency.value = hz
      gain.gain.setValueAtTime(0.0001, t)
      gain.gain.exponentialRampToValueAtTime(loud, t + 0.008)
      gain.gain.exponentialRampToValueAtTime(0.0001, t + len)
      osc.connect(gain).connect(ctx.destination)
      osc.start(t); osc.stop(t + len + 0.02)
    }
  } catch { /* a sound that cannot play is never an error */ }
}
