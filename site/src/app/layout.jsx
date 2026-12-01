import '@fontsource-variable/geist'
import '@fontsource-variable/geist-mono'
import './globals.css'

export const metadata = {
  title: { default: 'Apex: a job-search agent that waits for your approval', template: '%s – Apex' },
  description: 'Apex finds roles that fit, fills each application from your profile and saved answers, and shows you every field before anything is sent. It runs on your own computer.',
}

// viewport-fit=cover lets the page run under a phone's notch and home indicator;
// globals.css pads the bar, the dock and the footer by env(safe-area-inset-*).
export const viewport = {
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
  themeColor: [
    { media: '(prefers-color-scheme: light)', color: '#f6f7f8' },
    { media: '(prefers-color-scheme: dark)', color: '#0c0d0f' },
  ],
}

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>
        <a className="skip" href="#main">Skip to content</a>
        {children}
      </body>
    </html>
  )
}
