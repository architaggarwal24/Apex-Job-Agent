# Apex UI — Next.js 16 + React 19

The UI of the Apex desktop app. The engine (the Python app) serves it to the Apex window and
it talks to the engine over `/api/*`.

## Run it

```bash
# once
cd frontend && npm install && cd ..

# the app: build once, then run the desktop app (it starts the engine, which serves out/)
cd frontend && npm run build && cd ..
cd desktop && npm run dev

# working on the UI with hot reload (developer mode, in a normal browser):
python main.py --dev-ui          # then open http://localhost:3000
```

## How the two halves are joined

| | developer mode (`--dev-ui`) | the app (`npm run build`) |
|---|---|---|
| Pages | Next dev server, `:3000` | static export in `frontend/out/`, served by the engine at `/` |
| `/api/*` | proxied by Next to the engine (`next.config.mjs`) | same origin, direct |
| Node needed at runtime | yes | **no** — only to build |

The window only ever talks to one origin, so the session cookie just works and
there is no CORS (which this project deliberately doesn't enable). In the app the engine also
refuses anything but the Apex window (`server/desktop_gate.py`); developer mode turns that off.

Every page is the Next app. The old `/jobs`, `/apply`, `/tracking` and `/setup`
URLs redirect to Applications or Today (`server/static_shell.py`).

## Layout

```
src/app/                  routes: page.jsx (Today), applications/, questions/, insights/, profile/, settings/
src/components/
  layout/AppShell         auth gate, top bar, phone tab bar, theme
  auth/Login              sign-in / first-run account creation
  applications/           Workspace (board, list, review queue), SidePanel, and its tabs
                          (Hunt, Apply, Prep), ReviewPanel, Ghostwriter, Analytics
  settings/               General, Providers, Sessions, Agent, Automation tabs, plus the answer
                          bank, autonomy, notifications, resumes and browser sections
src/lib/
  api.js                  fetch wrapper (an expired session reloads into the login view)
  backend.js              backend origin for the apply WebSocket, which the dev proxy can't carry
  live.js                 live updates and keyboard shortcuts for the Applications workspace
  stages.js, filters.js   stage names/labels and the Applications filters (URL form)
  insights.js, me.js      helpers for Today/Insights, and who is signed in (owner or not)
  theme.js, prefs.js, presets.js   appearance and provider presets
next.config.mjs           dev proxy vs. static export, chosen by build phase
```

Optional env: `NEXT_PUBLIC_BACKEND_ORIGIN` (dev target for the apply WebSocket,
default `http://localhost:8000`), `APEX_BACKEND_ORIGIN` (dev proxy target,
default `http://127.0.0.1:8000`).

## License

Part of [Apex Job Agent](../README.MD); see [LICENSE](../LICENSE).
