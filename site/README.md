# Apex website

The public site for Apex: the landing page, sign-in and accounts, the dashboard, and the legal pages.
It is a static Next.js export (`out/`). Accounts and synced data live in Supabase.

## Pages

| Path | What it is |
|---|---|
| `/` | Landing page: one flight through a valley drawn live in 3D. Job slips blow past, become a sorted board, fill a form, then everything freezes until you press Approve; then the stream of sent applications, the app itself (recorded), every system it can fill, the specs, and dawn with the download |
| `/signup/`, `/signin/` | Create an account, sign in (Supabase email + password) |
| `/forgot/`, `/reset/` | Password reset: send the link, then choose a new password |
| `/dashboard/` | Synced applications, computers, profile summary, account (remove synced data, delete account) |
| `/privacy/`, `/terms/`, `/eula/`, `/licenses/` | Legal pages: **drafts, have them reviewed by a lawyer before launch** |

## Set up

1. **Supabase project.** Create one at supabase.com, then run
   [`supabase/migrations/0001_accounts_and_sync.sql`](supabase/migrations/0001_accounts_and_sync.sql)
   in the SQL editor (or `supabase db push`). It creates the tables, row-level security and the
   `delete_my_account` / `clear_my_synced_data` functions.
2. **Auth settings** (Authentication → URL configuration): set the Site URL to your domain and add
   `https://<your-domain>/dashboard/` and `https://<your-domain>/reset/` to the redirect URLs.
   Keep "Confirm email" on, and add your own SMTP sender (Authentication → Emails): the built-in
   one sends only a few emails an hour.
3. **Environment.** Copy `.env.example` to `.env.local` and fill in:
   - `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (Project Settings → API)
   - `NEXT_PUBLIC_DOWNLOAD_URL`: where the Windows download lives. Leave it empty until the
     installer exists, and the site shows "Join the early access" instead.
   - `NEXT_PUBLIC_CONTACT_EMAIL`: the address for privacy and support requests. The privacy policy
     points people here, so set it before launch.
   - `NEXT_PUBLIC_PRICE` (optional): shown in the hero and the closing strip. Unset it reads `Beta`;
     set it to your plan's price later, or to an empty value to show the version.
   - `NEXT_PUBLIC_VERSION`: the current release, e.g. `0.1.0`. When the download URL is a GitHub
     `/releases/latest` link, the buttons point straight at `Apex_<version>_x64-setup.exe` and the `.msi`,
     so bump this with every release.
4. **Run it:** `npm install`, then `npm run dev` (http://localhost:3100) or `npm run build` (static files in `out/`).

## Deploy

The site lives in `site/` in the app's repository. Any static host works. On Vercel: import the
repository with **Root Directory `site`**, set the environment variables, and deploy.
`vercel.json` skips a redeploy when a commit does not change `site/`.
The build command is `npm run build` and the output directory is `out`. The app repository's
`docs/LAUNCH.md` has the whole launch in order (Supabase, email sender, releases, the first download).

## Connect the desktop app

In the app's `.env`, set `APEX_CLOUD_URL` and `APEX_CLOUD_ANON_KEY` to the same Supabase URL and anon key.
Then go to Settings › You & alerts › Apex account & sync, sign in, and press Sync now.
The app sends only the summary listed on the privacy page (see `core/cloud.py` in the app).

## Security notes

- The anon key is public by design. Every table has row-level security, so a signed-in user can only
  read and write their own rows. Never put the `service_role` key in this site or the app.
- Account deletion runs `delete_my_account()` (security definer), which deletes the caller's
  `auth.users` row. Every table references it with `on delete cascade`.

## Pictures, the recording and the motion

- `public/reel/` holds the recording of the app (Apex 0.1.0 with example data; the candidate "Asha Rao"
  is made up) as WebM and MP4 in dark and light, with a WebP poster each. It loads only when it scrolls
  into view, and waits for a tap when motion is reduced or Save-Data is on.
- `src/film/film.js` is the page's one clock: it smooths scrolling and tells every scene how far it is.
  `src/film/world.js` draws the valley (three.js: contour lines, up to 2,600 paper slips, one lamp) and holds
  the camera's flight (`PATH`) and what the slips are doing (`SMS`), both by section number (`data-s` in the markup).
- Words mark themselves with `data-clear`, and the picture dims itself behind them, so text stays readable.
- Three things stop the motion: **Pause motion** in the bar (remembered), the freeze at Approve, and the
  system's reduced-motion setting, which loads no 3D at all and shows every scene finished. The page also reads
  fully without WebGL or JavaScript. A slow machine gets a lower resolution before it gets fewer frames.
- To record the app again: run it with example data (invented companies only), capture 1280 x 800, and save
  `reel-dark` and `reel-light` as `.mp4`, `.webm` and a `.webp` poster.
- The page opens dark. The switch in the bar changes to light (and back) with one transition, and the
  choice is remembered on that browser.
