// frontend/src/lib/theme.js
'use client'
import { createContext, useContext } from 'react'

// Preview data for the appearance picker (Settings > General): the two variants of the
// one look. The colours MUST match globals.css — tests/test_frontend_themes.py enforces
// that, so the CSS can't change while its preview quietly keeps showing the old look.
export const THEMES = [
  { id: 'light', name: 'Light', tagline: 'Pale board, dark ink, amber for your call',
    bg: '#e9ece7', bg2: '#e0e4dd', panel: '#f7f8f5', bdr: '#c0c8be', txt: '#14181a', mut: '#4b5651', acc: '#234fb8', call: '#e9a21a' },
  { id: 'dark', name: 'Dark', tagline: 'Night desk, light ink, amber for your call',
    bg: '#111517', bg2: '#0c0f11', panel: '#1a1f22', bdr: '#3a4347', txt: '#e8ece6', mut: '#a5b0aa', acc: '#8fb0ff', call: '#f0ae2e' },
]

export const PrefsContext = createContext({
  prefs: null, setPref: () => {}, resetPrefs: () => {},
})
export const usePrefs = () => useContext(PrefsContext)
