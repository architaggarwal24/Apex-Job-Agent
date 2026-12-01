// The Apex mark: a peak over a baseline (the same shape as the desktop app's icon).
export default function Mark() {
  return (
    <span className="mark" aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
        <path d="M5 17.5 12 6l7 11.5" /><path d="M8.5 17.5h7" />
      </svg>
    </span>
  )
}
