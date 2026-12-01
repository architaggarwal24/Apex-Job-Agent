// One slow line of the questions Apex answers for you. Information, not decoration:
// these are real fields from the profile and the answer bank. Pauses on hover; still
// under reduced motion.
const FIELDS = ['Full name', 'Notice period', 'Expected salary', 'Current CTC', 'Years of experience', 'Willing to relocate?',
  'Work authorization', 'Graduation year', 'LinkedIn profile', 'Portfolio', 'Cover letter', 'Why this company?', 'Resume upload', 'Earliest start date']

export default function Marquee() {
  const run = hidden => FIELDS.map(f => <span key={f + hidden} aria-hidden={hidden || undefined}><b>{f}</b> filled</span>)
  return (
    <div className="marquee" role="note" aria-label="Fields Apex fills from your profile and saved answers">
      <div className="marquee-track">{run(false)}{run(true)}</div>
    </div>
  )
}
