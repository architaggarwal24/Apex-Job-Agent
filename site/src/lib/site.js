// src/lib/site.js - names, links and contact details used across the site, in one place.
export const SITE = {
  name: 'Apex',
  product: 'Apex Job Agent',
  publisher: 'Archit Aggarwal',
  jurisdiction: 'India',
  contact: process.env.NEXT_PUBLIC_CONTACT_EMAIL || '',
  download: process.env.NEXT_PUBLIC_DOWNLOAD_URL || '',
  updated: '28 November 2026',
}

export const LEGAL = [
  ['/privacy/', 'Privacy policy'],
  ['/terms/', 'Terms of service'],
  ['/eula/', 'Licence agreement'],
  ['/licenses/', 'Open-source licences'],
]
