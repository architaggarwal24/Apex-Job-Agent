# Apex design system: Dispatch + Signal

Apex runs your job search the way a control room runs departures. Two ideas, one system:

- **Dispatch** is the frame. A top bar, a live strip that shows what the agent is doing now,
  every application on a board grouped by stage, and on every row the reason it is there.
- **Signal** is the moment of decision. One job, large. A ring with one segment for every field
  the agent filled. A row of keys along the bottom, each showing the key that presses it.

Rule of thumb: **looking is Dispatch, deciding is Signal.** A list, a board, a table or a form is
calm and flat. Only a screen that asks you to decide gets the ring and the keys.

Tokens live in `frontend/src/app/globals.css` (both themes), the frame in `shell.css`, Applications in
`applications.css`, every other page in `pages.css`. No colour or font is written outside a token.

## 1. Colour

Colour means **stage**, never decoration. If something is amber, it is waiting for you.

| Token | Light | Dark | Means |
|---|---|---|---|
| `--bg` | `#E9ECE7` | `#111517` | The board |
| `--bg2` | `#E0E4DD` | `#0C0F11` | Top bar, wells |
| `--panel` | `#F7F8F5` | `#1A1F22` | The selected row, panels, keys |
| `--panel2` | `#EEF1EB` | `#22282B` | Hover, raised rows |
| `--bdr` / `--bdr-soft` | `#C0C8BE` / `#D3D9D0` | `#3A4347` / `#283033` | Rules |
| `--txt` / `--mut` / `--faint` | `#14181A` / `#4B5651` / `#75807A` | `#E8ECE6` / `#A5B0AA` / `#77827D` | Ink |
| `--call` / `--on-call` | `#E9A21A` / `#2B1C00` | `#F0AE2E` / `#241700` | **Your call.** The only loud colour, on fills only |
| `--call-soft` | `#F4E2BA` | `#3A2D12` | Behind "your call" text |
| `--ylw` | `#754B00` | `#F0B44A` | Amber when it has to be text |
| `--acc` | `#234FB8` | `#8FB0FF` | The agent is working; links; focus; selection |
| `--talk` | `#0B626C` | `#5FC4CF` | In talks (interviews) |
| `--grn` | `#17633F` | `#6CCB9B` | Sent, offer, done |
| `--red` | `#A4281F` | `#FF9488` | Failed, destructive |

- One amber button per view, and it is the thing you came to decide.
- Buttons that are not a decision are ink (`.btn.primary`) or plain (`.btn`).
- Every text pair is 4.5:1 or better on every surface; `tests/test_frontend_themes.py` checks it.

## 2. Type

- **Ronzino** (400, 500, 700) for everything you read. Tabular figures wherever numbers line up.
- **Necto Mono** (400) only for what a departures board prints: stage labels, clock times, scores,
  keyboard keys. Never for paragraphs, headings or buttons.
- Both are free under the SIL Open Font License. ₹ falls back to the system font.

| Role | Size / line | Weight |
|---|---|---|
| Decision title (one per screen) | 44 / 1.04, tracking -0.03em | 700 |
| Page title | 28 / 1.1, -0.025em | 700 |
| Panel title | 24 / 1.15, -0.02em | 700 |
| Section title | 15 / 1.3 | 700 |
| Body, row title | 15 / 1.45 | 400, 500 |
| Secondary | 13 / 1.45 | 400 |
| Board label, time | 13 mono | 400 |

Sentence case everywhere. No tiny uppercase labels, no gradient text, no single word in italics.

## 3. Space, radius, depth, glass

- Space: 4, 8, 12, 16, 24, 32, 48. The density setting multiplies it.
- Radius by what a thing **is**: board label 4, control 8, key and popover 12, the decision sheet 20.
  Rows, groups and page sections have none: they are ruled, not boxed.
- Depth: rules by default. **Keys** have a 3 px edge you can see being pressed.
  Only floating layers cast a shadow.
- Glass (`--glass`, blur 18 px, a 1 px lit top edge) is only for layers that float over content:
  menus, the command palette, the filter panel, toasts, the key dock, the phone tab bar. The fill is
  84% opaque so text stays readable; browsers without `backdrop-filter` get a solid fill.

## 4. Motion

`motion` is the only animation library. Entering uses ease-out, leaving is about twice as fast.

| What | How long | Why it moves |
|---|---|---|
| Key press, button press | 90 ms | It went down |
| Hover | 120 ms | |
| Row changes group, card moves column | spring 420 / 36 | Shows where it went |
| Stage label flips, one letter after another | 40 ms apart, under 500 ms | The stage really changed |
| Ring segments fill | 14 ms apart, once | Shows how many fields there are |
| Panel in / out | 200 / 110 ms | |

**Signature moment (full intensity, once per application):** you press *Approve and send*. The key
goes down, the ring's gaps close and it turns green, two notes play, and the sheet lifts away. When
the application really leaves, its label on the board flips to *Sent* and the row drops into that
group. The label never says *Sent* before the server does.

Nothing else animates by itself except the live strip's marker, and only while the agent works.
With reduced motion: no flips, no travel, no ring fill; states change at once.

## 5. Sound

Made in the app with Web Audio: no files, nothing to license. On by default, quiet, with a switch in
the top bar and in Settings. Browsers allow sound only after your first click or key press.

| Cue | Sound | When |
|---|---|---|
| Key | a 30 ms tick | A decision key goes down |
| Your call | two soft notes, falling | An application starts waiting for you |
| Sent off | two notes, rising | You approve |
| No | one low note | The server refused |

At most one cue every 120 ms. Every cue also has something to see.

## 6. Layout

- **Top bar, 56 px:** mark, seven pages, live strip, search, sound, theme, account.
- Under 1180 px the live strip shortens and the account menu holds sound and theme.
- Under 800 px the pages move to a glass tab bar at the bottom: Today, Applications, Questions,
  Resume, More.
- **Board:** full width, or board + a panel up to 544 px. Rows are ruled and grouped by stage.
- **Decision sheet:** one 20 px sheet, the queue at its right, the key dock under it. On a phone the
  dock sits above the tab bar and the queue becomes "1 of 4".
- No horizontal page scroll at 375, 768 or 1440. Touch targets are at least 44 px.

## 7. The pages

Pages are **ruled, not boxed**: a heading, a rule, its content. A box is only for something you pick up
(the decision sheet, a board card, a choice) or that floats.

| Page | Leads with | Its own part |
|---|---|---|
| Today | One sentence: what the day comes down to, and one amber way in | Six figures on a line; the agent's next departure as a countdown |
| Applications | The board | The Review sheet: ring and keys |
| Questions | The question itself, large | The first one that holds up an application has the amber button |
| Insights | Rates on a line | The flow: point at a job site and see where its applications ended up |
| Profile | The fields, empty ones dashed | Save dock |
| Resume | Sections, editor and the printed page side by side | The page follows as you type; on a phone it is its own tab |
| Settings | Each setting as a line: its name, what is set now, what we suggest | Start here: a ring with a segment per step |
| Sign in | What Apex does, shown once | An application fills in and stops at your key |

- **Flow chart:** bands wear the stage colour of the result, labels stay ink, every number is also in the
  table under it. Hover, focus or tap follows one site or result; the rest fades.
- **Save dock:** there only while something is unsaved. It never covers a field for nothing.
- **Setup steps:** one open at a time, starting with the next one to do.
- **Rates** never show for a small group; the row says how many more it needs.

## 8. Components and their states

| Component | Rest | Hover | Pressed | Focus | Busy | Done | Disabled |
|---|---|---|---|---|---|---|---|
| **Key** | panel, 3 px edge | edge darkens, rises 1 px | sinks 3 px, edge gone (mouse, touch or keyboard) | 2 px accent ring | spinner replaces the icon | check, green | 45%, no edge |
| **Key, your call** | amber, wider | lighter | sinks | ring | "Sending" | green, "On its way" | 45% |
| **Button** | plain, 1 px rule | panel2 | scale .98 | ring | spinner + verb | | 45% |
| **Button, primary** | ink | ink 88% | scale .98 | ring | spinner | | 45% |
| **Board row** | ruled | panel2 | | inset ring | | label flips | |
| **Board row, selected** | panel + 3 px stage bar | | | | | | |
| **Board label** | mono, 8 px stage square, fixed width | | | | square pulses while the agent works | | |
| **Route stop (tabs)** | stage dot, name, count | name turns ink | | ring | dot travels while working | | empty: faint, still clickable |
| **Fit ring** | one segment per field; amber = check this | the row's segment thickens | | | segments fill as they arrive | gaps close, green | no packet: 20 segments of the score |
| **Field row** | label, value, source | value underlined | | ring on the value | "Saving" | value flashes green once | |
| **Input** | panel, rule | rule darkens | | accent rule + 3 px halo | | | 45% |
| **Toggle** | well | | | ring | | accent | 45% |
| **Toast** | glass; with Undo, a 6 s line runs out | | | | | | |
| **Empty** | what belongs here, and one action | | | | | | |
| **Loading** | skeleton rows in the row's own shape | | | | | | |
| **Error** | what failed, what to do | | | | | | |

## 9. Icons and mark

- **Phosphor** (MIT), regular weight at rest, fill when active. Nothing drawn by emoji.
- **Mark:** an open peak with one amber signal under it: the summit, and the light that says it is
  your turn.

## 10. Words

Say what happened and why, in the user's words: "Asks your notice period", not "Blocked: question".
A button says what it does ("Approve and send"), and the message after it uses the same verb.
