// src/lib/signedIn.js - "is someone signed in on this browser?" without loading the Supabase
// library: Supabase keeps the session in localStorage under sb-<project>-auth-token. Only a
// hint for the nav's link; the dashboard itself checks the real session.
'use client'
import { useEffect, useState } from 'react'

export function useSignedInHint() {
  const [signedIn, setSignedIn] = useState(false)
  useEffect(() => {
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i) || ''
        if (k.startsWith('sb-') && k.endsWith('-auth-token') && localStorage.getItem(k)) { setSignedIn(true); return }
      }
    } catch (e) { /* storage blocked: show Sign in */ }
  }, [])
  return signedIn
}
