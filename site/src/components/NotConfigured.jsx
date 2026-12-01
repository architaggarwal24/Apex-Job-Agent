export default function NotConfigured() {
  return (
    <p className="note" role="status">Accounts are not switched on for this site yet. Set <code>NEXT_PUBLIC_SUPABASE_URL</code> and
      <code> NEXT_PUBLIC_SUPABASE_ANON_KEY</code>, then rebuild.</p>
  )
}
