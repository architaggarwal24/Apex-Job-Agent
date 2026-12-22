import Legal from '@/components/Legal'

export const metadata = { title: 'Open-source licences' }

const APP = [
  ['FastAPI', 'MIT', 'https://github.com/fastapi/fastapi'],
  ['Uvicorn', 'BSD-3-Clause', 'https://github.com/encode/uvicorn'],
  ['python-multipart', 'Apache-2.0', 'https://github.com/Kludex/python-multipart'],
  ['websockets', 'BSD-3-Clause', 'https://github.com/python-websockets/websockets'],
  ['OpenAI Python SDK', 'Apache-2.0', 'https://github.com/openai/openai-python'],
  ['Anthropic Python SDK', 'Apache-2.0', 'https://github.com/anthropics/anthropic-sdk-python'],
  ['google-genai', 'Apache-2.0', 'https://github.com/googleapis/python-genai'],
  ['Playwright for Python', 'Apache-2.0', 'https://github.com/microsoft/playwright-python'],
  ['browser-use', 'MIT', 'https://github.com/browser-use/browser-use'],
  ['python-jobspy', 'MIT', 'https://github.com/speedyapply/JobSpy'],
  ['pdfplumber', 'MIT', 'https://github.com/jsvine/pdfplumber'],
  ['APScheduler', 'MIT', 'https://github.com/agronholm/apscheduler'],
  ['python-dotenv', 'BSD-3-Clause', 'https://github.com/theskumar/python-dotenv'],
  ['Requests', 'Apache-2.0', 'https://github.com/psf/requests'],
  ['HTTPX', 'BSD-3-Clause', 'https://github.com/encode/httpx'],
  ['cryptography', 'Apache-2.0 or BSD-3-Clause', 'https://github.com/pyca/cryptography'],
  ['itsdangerous', 'BSD-3-Clause', 'https://github.com/pallets/itsdangerous'],
  ['Tauri (desktop app shell)', 'MIT or Apache-2.0', 'https://github.com/tauri-apps/tauri'],
  ['PyInstaller (engine packaging)', 'GPL-2.0 with bootloader exception', 'https://github.com/pyinstaller/pyinstaller'],
  ['Next.js', 'MIT', 'https://github.com/vercel/next.js'],
  ['React', 'MIT', 'https://github.com/facebook/react'],
  ['Motion', 'MIT', 'https://github.com/motiondivision/motion'],
  ['Phosphor Icons', 'MIT', 'https://github.com/phosphor-icons/react'],
  ['Ronzino', 'SIL Open Font License 1.1', 'https://github.com/collletttivo/ronzino'],
  ['Necto Mono', 'SIL Open Font License 1.1', 'https://github.com/collletttivo/necto-mono'],
]
const SITE_ONLY = [
  ['Supabase JS', 'MIT', 'https://github.com/supabase/supabase-js'],
  ['three.js', 'MIT', 'https://github.com/mrdoob/three.js'],
  ['Next.js and React', 'MIT', 'https://github.com/vercel/next.js'],
  ['Lucide', 'ISC', 'https://github.com/lucide-icons/lucide'],
  ['Ronzino and Necto Mono', 'SIL Open Font License 1.1', 'https://github.com/collletttivo'],
]

function Table({ rows }) {
  return (
    <table>
      <thead><tr><th>Component</th><th>Licence</th></tr></thead>
      <tbody>{rows.map(([n, l, u]) => <tr key={n}><td><a href={u} rel="noreferrer">{n}</a></td><td>{l}</td></tr>)}</tbody>
    </table>
  )
}

export default function Page() {
  return (
    <Legal title="Open-source licences">
      <p>Apex is proprietary software built with the open-source components below. Each one is used under its own licence, and the full licence text
        ships with the component. Thank you to everyone who maintains them.</p>
      <h2>In the Apex desktop app</h2>
      <Table rows={APP} />
      <h2>In this website</h2>
      <Table rows={SITE_ONLY} />
      <p style={{ marginTop: '1.5rem' }}>Apex drives a Chromium-based browser you already have installed, through Playwright. The browser is distributed by its vendor under its own terms
        and is not bundled with Apex. Packages these components depend on are under their own licences, listed in each package's metadata.</p>
    </Legal>
  )
}
