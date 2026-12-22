'use client'
// A split-flap label: a row of cells that turn over to a new word, like the app's stage labels.
// flapTo(el, text) turns it. The cells are decoration; `text` is what a screen reader gets.
const GLYPHS = 'ABCDEFGHIKLMNOPRSTUVY0123456789'

export default function Flap({ text = '', len, className = '', say = true }) {
  const n = len || text.length
  return (
    <span className={`flap ${className}`} data-text={text}>
      {say && <span className="sr">{text}</span>}
      {Array.from({ length: n }, (_, i) => <i key={i} aria-hidden="true">{text[i] || ' '}</i>)}
    </span>
  )
}

const turn = c => c.animate?.([{ transform: 'rotateX(-92deg)' }, { transform: 'rotateX(0)' }], { duration: 90, easing: 'ease-out' })

export function flapTo(el, text, { gap = 22, spins = 3 } = {}) {
  if (!el || el.dataset.text === text) return
  el.dataset.text = text
  const sr = el.querySelector('.sr'); if (sr) sr.textContent = text
  el.querySelectorAll('i').forEach((c, i) => {
    const want = text[i] || ' '
    if (c.textContent === want) return
    const n = spins + (i % 3)
    for (let k = 0; k <= n; k++) setTimeout(() => {
      if (el.dataset.text !== text) return
      c.textContent = k === n ? want : GLYPHS[(i * 7 + k * 11 + text.length) % GLYPHS.length]
      turn(c)
    }, i * gap + k * 62)
  })
}
