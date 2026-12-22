import '@fontsource/ronzino/latin-400.css'
import '@fontsource/ronzino/latin-500.css'
import '@fontsource/ronzino/latin-700.css'
import '@fontsource/necto-mono/latin-400.css'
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
  themeColor: '#111517',
}

// Before the first paint: the remembered look (dark unless you switched to light), and
// html.moving when the visitor has not asked for reduced motion, so the home page can set
// its scenes up without a flash. Without JavaScript the page stays dark and still.
const BOOT = `(function(){var d=document.documentElement;try{if(localStorage.getItem('apex-theme')==='light')d.dataset.theme='light'}catch(e){}
if(!matchMedia('(prefers-reduced-motion: reduce)').matches){d.classList.add('moving');try{if(localStorage.getItem('apex-motion')==='off')d.classList.add('paused')}catch(e){}}})()`

export default function RootLayout({ children }) {
  return (
    <html lang="en" data-theme="dark" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: BOOT }} /></head>
      <body>
        <a className="skip" href="#main">Skip to content</a>
        {children}
      </body>
    </html>
  )
}
