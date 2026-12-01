// True only once `on` has stayed true for `ms`: a skeleton that never flashes on a fast load.
'use client'
import { useEffect, useState } from 'react'

export function useDelayed(on, ms = 300) {
  const [late, setLate] = useState(false)
  useEffect(() => {
    if (!on) { setLate(false); return undefined }
    const t = setTimeout(() => setLate(true), ms)
    return () => clearTimeout(t)
  }, [on, ms])
  return late
}
