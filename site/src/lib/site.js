// src/lib/site.js - names, links, facts and contact details used across the site, in one place.
// Every number here is one you can check: the source is in the comment beside it.

const download = process.env.NEXT_PUBLIC_DOWNLOAD_URL || ''

export const SITE = {
  name: 'Apex',
  product: 'Apex Job Agent',
  publisher: 'Archit Aggarwal',
  jurisdiction: 'India',
  contact: process.env.NEXT_PUBLIC_CONTACT_EMAIL || '',
  download,
  // Shown in the dock and the closing strip: "Beta" until the plans exist, then e.g. "₹499 once".
  // Set NEXT_PUBLIC_PRICE to change it; set it to an empty value to show the version instead.
  price: process.env.NEXT_PUBLIC_PRICE ?? 'Beta',
  // The release the download buttons point at. Bump it with every release (core/config.py VERSION).
  version: process.env.NEXT_PUBLIC_VERSION || '0.1.0',
  updated: '2 December 2026',
  // One review, set as the pull-quote. Only a real one, with the name of who said it:
  // { text: '...', name: 'Name', role: 'Backend engineer, Pune' }. Left empty, the section is not shown.
  review: null,
}

// A download link that is a GitHub "latest release" page can point straight at the file instead.
const LATEST = /\/releases\/latest\/?$/
export function downloads() {
  if (!SITE.download) return []
  if (!LATEST.test(SITE.download)) return [{ id: 'page', label: 'Download for Windows', href: SITE.download }]
  const base = SITE.download.replace(/\/$/, '')
  return [
    { id: 'exe', label: 'Setup (.exe)', href: `${base}/download/Apex_${SITE.version}_x64-setup.exe` },
    { id: 'msi', label: 'Windows Installer (.msi)', href: `${base}/download/Apex_${SITE.version}_x64_en-US.msi` },
  ]
}

// Facts the page states, each with where it comes from.
export const FACTS = {
  windows: 'Windows 10 and 11, 64-bit',
  installerMb: 99,          // Apex_0.1.0_x64-setup.exe, 99,221,730 bytes, built 27 November 2026
  providers: 6,             // db/settings_db.py PROVIDERS: NVIDIA, OpenRouter, Gemini, Ollama, Anthropic, OpenAI
  sites: 26,                // APPLY_SITES below: applier/origin.py KNOWN_APPLY_SITES has 30 web addresses for these 26
  syncedFields: 17,         // core/cloud.py SYNCED_PROFILE_FIELDS in Apex 0.1.0
}

export const LEGAL = [
  ['/privacy/', 'Privacy policy'],
  ['/terms/', 'Terms of service'],
  ['/eula/', 'Licence agreement'],
  ['/licenses/', 'Open-source licences'],
]

// The application systems and job boards behind applier/origin.py KNOWN_APPLY_SITES, by name
// (Workday has three addresses there; Personio and Zoho Recruit have two each).
export const APPLY_SITES = [
  'Greenhouse', 'Lever', 'Workday', 'Ashby', 'SmartRecruiters', 'iCIMS', 'Jobvite', 'BambooHR', 'Workable',
  'Recruitee', 'Breezy HR', 'Teamtailor', 'Personio', 'SuccessFactors', 'Taleo', 'Oracle Cloud', 'Darwinbox', 'Keka',
  'Zoho Recruit', 'Freshteam', 'LinkedIn', 'Indeed', 'Naukri', 'Instahyre', 'Wellfound', 'Cutshort',
]
