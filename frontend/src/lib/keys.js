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
