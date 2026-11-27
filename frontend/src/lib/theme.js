// frontend/src/lib/theme.js
'use client'
import { createContext, useContext } from 'react'

// Preview data for the appearance picker (Settings > General): the two variants of the
// one look. The colours MUST match globals.css — tests/test_frontend_themes.py enforces
// that, so the CSS can't change while its preview quietly keeps showing the old look.
export const THEMES = [
  { id: 'light', name: 'Paper', tagline: 'Warm paper, black ink, ink-blue accent',
    bg: '#f2f1ee', bg2: '#e9e8e4', panel: '#faf9f7', bdr: '#c9c8c7', txt: '#101014', mut: '#5e5e60', acc: '#1659c4' },
  { id: 'dark', name: 'Night', tagline: 'Near-black, paper text, soft blue accent',
    bg: '#121316', bg2: '#0b0b0c', panel: '#18191d', bdr: '#363739', txt: '#f2f1ee', mut: '#a2a2a0', acc: '#8db8ff' },
]

export const PrefsContext = createContext({
  prefs: null, setPref: () => {}, resetPrefs: () => {},
})
export const usePrefs = () => useContext(PrefsContext)
