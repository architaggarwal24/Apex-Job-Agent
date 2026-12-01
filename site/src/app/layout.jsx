import '@fontsource-variable/inter'
import '@fontsource-variable/archivo'
import '@fontsource-variable/geist-mono'
import './globals.css'

export const metadata = {
  title: { default: 'Apex: a job-search agent that waits for your approval', template: '%s · Apex' },
  description: 'Apex finds roles that fit, fills each application from your profile and saved answers, and shows you every field before anything is sent. It runs on your own computer.',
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
