// frontend/src/lib/theme.js
'use client'
import { createContext, useContext } from 'react'

// Preview data for the appearance picker (Settings > General): the two variants of the
// one look. The colours MUST match globals.css — tests/test_frontend_themes.py enforces
// that, so the CSS can't change while its preview quietly keeps showing the old look.
export const THEMES = [
  { id: 'light', name: 'Light', tagline: 'Cool white, near-black ink, blue accent',
    bg: '#f6f7f8', bg2: '#eceef0', panel: '#ffffff', bdr: '#d5d8dc', txt: '#0b0c0e', mut: '#5c626b', acc: '#1f5fd6' },
  { id: 'dark', name: 'Dark', tagline: 'Near-black, light ink, soft blue accent',
    bg: '#0c0d0f', bg2: '#08090a', panel: '#15171a', bdr: '#2c3036', txt: '#edeef0', mut: '#9ba1aa', acc: '#7aa7ff' },
]

export const PrefsContext = createContext({
  prefs: null, setPref: () => {}, resetPrefs: () => {},
})
export const usePrefs = () => useContext(PrefsContext)
