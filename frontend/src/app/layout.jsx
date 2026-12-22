// frontend/src/app/layout.jsx
import '@fontsource/ronzino/400.css'
import '@fontsource/ronzino/500.css'
import '@fontsource/ronzino/700.css'
import '@fontsource/necto-mono/400.css'
import './globals.css'
import './shell.css'
import './applications.css'
import './pages.css'
import AppShell from '@/components/layout/AppShell'
import { INIT_SCRIPT } from '@/lib/prefs'

export const metadata = {
  title: 'Apex Job Agent',
  description: 'Autonomous job application agent',
}

// INIT_SCRIPT runs before first paint, so the saved theme and preferences are in
// effect with no flash of the default look. suppressHydrationWarning on <html> is
// because of exactly this: the attributes change before React hydrates.
// favicon.ico / icon.png / apple-icon.png next to this file are picked up by Next
// as the app's icons and exported at /favicon.ico etc.
export default function RootLayout({ children }) {
  return (
    <html lang="en" data-theme="dark" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: INIT_SCRIPT }} /></head>
      <body><AppShell>{children}</AppShell></body>
    </html>
  )
}
