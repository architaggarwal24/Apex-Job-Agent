// frontend/src/components/ui/Key.jsx
//
// A decision key: a real button that looks and moves like the keyboard key that presses it.
// It sinks under the mouse, a finger, or the matching key on the keyboard (`match`: the
// KeyboardEvent.key values; display only - what the key DOES is the page's own shortcut).
//   tone   plain | call (yours to decide, amber) | danger
//   state  '' | busy | done
'use client'
import { useEffect, useState } from 'react'
import { Check } from '@/components/icons'
import { play } from '@/lib/sound'

const typing = el => el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))

export default function Key({ k, icon: Icon, children, tone = 'plain', state = '', match = [], live = true, className = '', ...rest }) {
  const [down, setDown] = useState(false)
  const off = rest.disabled || !live
  const names = match.join()
  useEffect(() => {
    if (off || !names) return undefined
    const set = names.split(',')
    const press = e => {
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || typing(e.target)) return
      if (set.includes(e.key) || set.includes(e.key.toLowerCase())) { setDown(true); play('key') }
    }
    const up = () => setDown(false)
    window.addEventListener('keydown', press); window.addEventListener('keyup', up); window.addEventListener('blur', up)
    return () => { window.removeEventListener('keydown', press); window.removeEventListener('keyup', up); window.removeEventListener('blur', up) }
  }, [names, off])
  return (
    <button type="button" {...rest} className={`key ${tone} ${state} ${down && !off ? 'down' : ''} ${className}`} aria-busy={state === 'busy' || undefined}
            onPointerDown={() => { if (!rest.disabled) play('key') }}>
      <span className="key-top">{state === 'busy' ? <span className="sp" /> : state === 'done' ? <Check weight="bold" /> : Icon ? <Icon weight={tone === 'call' ? 'fill' : 'regular'} aria-hidden="true" /> : null}
        {k && <span className="key-k" aria-hidden="true">{k}</span>}</span>
      <span className="key-l">{children}</span>
    </button>
  )
}
