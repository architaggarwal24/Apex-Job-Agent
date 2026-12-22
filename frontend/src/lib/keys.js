// frontend/src/lib/keys.js
//
// The modifier key to show in shortcut hints: ⌘ on a Mac, Ctrl everywhere else. The first
// render says Ctrl (the static export has no navigator), then the client corrects it.
'use client'
import { useEffect, useState } from 'react'

export function isMac(nav = typeof navigator === 'undefined' ? null : navigator) {
  if (!nav) return false
  const p = nav.userAgentData?.platform || nav.platform || nav.userAgent || ''
  return /mac|iphone|ipad|ipod/i.test(p)
}

export function useModKey() {
  const [mod, setMod] = useState('Ctrl')
  useEffect(() => { if (isMac()) setMod('⌘') }, [])
  return mod
}

// Enter that should act (save, send, run): not the Enter that confirms a word being typed
// with an input method (Japanese, Chinese, Korean…). isComposing is the standard check;
// keyCode 229 covers Safari/WebKit, which ends the composition before that keydown arrives.
export function isEnter(e) {
  if (e.key !== 'Enter') return false
  const n = e.nativeEvent || e
  return !(n.isComposing || n.keyCode === 229)
}
