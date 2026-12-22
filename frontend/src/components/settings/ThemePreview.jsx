// frontend/src/components/settings/ThemePreview.jsx
'use client'

// A miniature of the real Applications screen in one variant's colours: the top bar, a few
// rows with their stage squares, the panel and its amber key.
export default function ThemePreview({ t }) {
  const line = (w, c, h = 5) => <div style={{ width: w, height: h, borderRadius: 2, background: c, opacity: c === t.mut ? 0.7 : 1 }} />
  const square = c => <div style={{ width: 6, height: 6, borderRadius: 2, background: c }} />
  return (
    <div style={{ display: 'grid', gridTemplateRows: '16px 1fr', height: 96, overflow: 'hidden', border: `1px solid ${t.bdr}`, borderRadius: 8, background: t.bg }} aria-hidden="true">
      <div style={{ display: 'flex', gap: 6, alignItems: 'center', padding: '0 8px', background: t.bg2, borderBottom: `1px solid ${t.bdr}` }}>
        {line(10, t.txt, 4)}{line(14, t.mut, 3)}{line(14, t.mut, 3)}{line(14, t.mut, 3)}</div>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 62px' }}>
        <div>{[t.call, t.call, t.acc].map((c, i) => (
          <div key={i} style={{ display: 'flex', gap: 7, alignItems: 'center', height: 26, padding: '0 8px', borderBottom: `1px solid ${t.bdr}`, background: i === 0 ? t.panel : 'transparent' }}>
            {square(c)}<div style={{ display: 'grid', gap: 3, flex: 1 }}>{line('75%', t.txt, 4)}{line('45%', t.mut, 3)}</div></div>))}</div>
        <div style={{ background: t.panel, borderLeft: `1px solid ${t.bdr}`, padding: 8, display: 'grid', alignContent: 'space-between' }}>
          <div style={{ display: 'grid', gap: 4 }}>{line('95%', t.txt, 5)}{line('60%', t.mut, 3)}</div>
          <div style={{ height: 15, borderRadius: 4, background: t.call }} /></div>
      </div>
    </div>
  )
}
