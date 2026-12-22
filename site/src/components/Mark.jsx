// The Apex mark: an open peak with one amber lamp under it, the light that says it is your turn.
export default function Mark() {
  return (
    <svg className="mark" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M3 20.5 12 4l9 16.5" stroke="currentColor" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" />
      <circle cx="12" cy="17.75" r="2.75" fill="var(--call)" />
    </svg>
  )
}
