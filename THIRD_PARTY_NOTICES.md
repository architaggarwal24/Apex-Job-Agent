# Third-party notices

Apex Job Agent is proprietary software. It uses the open-source components below, each under
its own licence. The full licence texts ship with each package (in `site-packages/` for Python,
`node_modules/` for the web UI) and are available at the project links.

## Python (server and runner)

| Package | Licence | Project |
|---|---|---|
| FastAPI | MIT | https://github.com/fastapi/fastapi |
| Uvicorn | BSD-3-Clause | https://github.com/encode/uvicorn |
| python-multipart | Apache-2.0 | https://github.com/Kludex/python-multipart |
| websockets | BSD-3-Clause | https://github.com/python-websockets/websockets |
| openai (Python SDK) | Apache-2.0 | https://github.com/openai/openai-python |
| anthropic (Python SDK) | Apache-2.0 | https://github.com/anthropics/anthropic-sdk-python |
| google-generativeai | Apache-2.0 | https://github.com/google/generative-ai-python |
| Playwright for Python | Apache-2.0 | https://github.com/microsoft/playwright-python |
| browser-use | MIT | https://github.com/browser-use/browser-use |
| python-jobspy | MIT | https://github.com/speedyapply/JobSpy |
| pdfplumber | MIT | https://github.com/jsvine/pdfplumber |
| APScheduler | MIT | https://github.com/agronholm/apscheduler |
| python-dotenv | BSD-3-Clause | https://github.com/theskumar/python-dotenv |
| Requests | Apache-2.0 | https://github.com/psf/requests |
| HTTPX | BSD-3-Clause | https://github.com/encode/httpx |
| cryptography | Apache-2.0 OR BSD-3-Clause | https://github.com/pyca/cryptography |
| itsdangerous | BSD-3-Clause | https://github.com/pallets/itsdangerous |

## Desktop app

| Package | Licence | Project |
|---|---|---|
| Tauri and its plugins (single-instance, updater, dialog, opener) | MIT or Apache-2.0 | https://github.com/tauri-apps/tauri |
| serde, serde_json, log | MIT or Apache-2.0 | https://github.com/serde-rs |
| PyInstaller (packages the engine; its bootloader exception lets the result be distributed under any licence) | GPL-2.0 with bootloader exception | https://github.com/pyinstaller/pyinstaller |

## Web UI

| Package | Licence | Project |
|---|---|---|
| Next.js | MIT | https://github.com/vercel/next.js |
| React, React DOM | MIT | https://github.com/facebook/react |
| Motion | MIT | https://github.com/motiondivision/motion |
| Lucide icons (lucide-react) | ISC | https://github.com/lucide-icons/lucide |
| Inter (via Fontsource) | SIL OFL 1.1 | https://github.com/rsms/inter |
| Archivo (via Fontsource) | SIL OFL 1.1 | https://github.com/Omnibus-Type/Archivo |
| Geist Mono (via Fontsource) | SIL OFL 1.1 | https://github.com/vercel/geist-font |

## Browser

Apex drives a Chromium-based browser through Playwright. Chromium is distributed by its
vendors under their own terms (BSD-3-Clause and others); Apex does not bundle it.

Transitive dependencies of the packages above are under their own licences, listed in each
package's metadata.
