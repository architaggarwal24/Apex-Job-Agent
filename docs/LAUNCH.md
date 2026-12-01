# Launching Apex

Everything that has to happen once, in order, to go from this repository to people downloading
Apex from the website. The code is ready; these steps need your accounts and keys.
Tick them off as you go. Names in `CAPS` are GitHub repository variables or secrets
(app repository > Settings > Secrets and variables > Actions).

## 1. A public repository for releases

The app repository goes private, and nobody outside it can download from a private
repository's releases. So installers, update files and ApexRunner.exe go to a small public one.

- [ ] Create a **public** repository, for example `apex-releases`, and tick "Add a README"
      (the workflow tags its `main` branch, so it needs one commit).
- [ ] Create a fine-grained token (GitHub > Settings > Developer settings > Fine-grained tokens):
      only that repository, permission **Contents: Read and write**, expiry one year (put a
      reminder in your calendar to renew it).
- [ ] In the **app** repository: secret `RELEASES_TOKEN` = the token, variable
      `RELEASES_REPO` = `architaggarwal24/apex-releases`.

## 2. Supabase (accounts and sync)

- [ ] Create a project at supabase.com. Pick the **Mumbai (ap-south-1)** region: closest to
      Indian users, and it keeps their data in India.
- [ ] SQL editor > paste and run `site/supabase/migrations/0001_accounts_and_sync.sql`.
      It is safe to run again.
- [ ] Authentication > Sign In / Providers > Email: keep **Confirm email** on.
- [ ] Authentication > Emails > SMTP settings: add a real email sender (Resend, Postmark,
      Amazon SES, Zoho...). Supabase's built-in sender only allows a few emails an hour and is
      meant for testing; without your own, sign-up confirmations stop arriving after the first few.
- [ ] Project Settings > API: copy the **Project URL** and the **anon public** key. Never copy
      the `service_role` key anywhere: it bypasses all security.
- [ ] In the app repository, variables `APEX_CLOUD_URL` and `APEX_CLOUD_ANON_KEY` = those two.
      The release build compiles them into the app, so "Apex account & sync" works on a fresh install.

## 3. The update key

Installed copies update themselves only from builds signed with this key. **Back it up**: if it
is lost, existing installs can never update again and everyone has to reinstall.

- [ ] In `desktop\`: `npx tauri signer generate -w "$HOME\.apex\apex-updater.key"` and choose a password.
- [ ] Secret `TAURI_SIGNING_PRIVATE_KEY` = the contents of `apex-updater.key`.
- [ ] Secret `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` = the password.
- [ ] Variable `TAURI_UPDATER_PUBKEY` = the contents of `apex-updater.key.pub`.
- [ ] Copy both files and the password into your password manager.

## 4. The website

The site lives in `site/` in this repository. Vercel deploys it from there, private repository included
(free on the Hobby plan for a personal GitHub account).

- [ ] Vercel > Add New > Project > import `Apex-Job-Agent` (give Vercel's GitHub app access to it when asked).
- [ ] **Root Directory: `site`**. Framework: Next.js; leave the build settings as they are.
      `site/vercel.json` skips a redeploy when a commit does not touch `site/`.
- [ ] Environment variables: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (from step 2),
      `NEXT_PUBLIC_CONTACT_EMAIL` (the address on the legal pages; required, or they say
      "the contact address published on this site"), and leave `NEXT_PUBLIC_DOWNLOAD_URL`
      empty for now (the site then shows "Join the early access").
- [ ] Deploy, then add your domain (Vercel > Settings > Domains).
- [ ] Back in Supabase > Authentication > URL Configuration: **Site URL** = `https://<your domain>`,
      **Redirect URLs** = `https://<your domain>/dashboard/` and `https://<your domain>/reset/`.
- [ ] Sign up on the live site with a real address, confirm the email, sign in, open the dashboard.
- [ ] Vercel's Hobby plan is for non-commercial use. Once Apex earns money, move to Vercel Pro
      (about USD 20 a month) or another host such as Cloudflare Pages (the site is plain static files).

## 5. Legal

The privacy policy, terms and licence agreement are drafts written to match what Apex does
(the privacy policy lists exactly which profile fields sync; `tests/test_cloud.py` checks the
app and the policy agree). Have a lawyer in India read them before launch. Points to raise:

- [ ] DPDP Act 2023: whether you need a named grievance officer and a stated response time
      (the policy says 30 days).
- [ ] Jurisdiction: the terms say "the courts of India"; a lawyer will usually name a city.
- [ ] Liability cap (₹1,000 for free users) and the "as is" wording in the terms and the EULA.
- [ ] Data stored outside India, if you pick a Supabase or email region outside India.
- [ ] Minimum age 18.

## 6. The first release

- [ ] Commit and push everything; the Tests workflow should be green.
- [ ] Make the app repository private (Settings > General > Danger zone). On GitHub Free, private
      repositories get 2,000 Actions minutes a month and Windows minutes count double: a release build
      takes about 20 minutes, so about 40 of them. Each push's tests use about 15 (the Windows test job
      counts double); if that gets tight, delete the `python-windows` job in `.github/workflows/tests.yml`.
- [ ] Tag and push: `git tag v0.1.0` then `git push origin v0.1.0`. The version must match
      `VERSION` in `core/config.py` (a test checks the app's four copies agree).
- [ ] Actions > Desktop release: wait for it to finish (about 15-20 minutes). Check the warnings:
      none about `APEX_CLOUD_URL` or the update key.
- [ ] In `apex-releases` > Releases: the draft has `Apex_0.1.0_x64-setup.exe`, the `.msi`,
      `ApexRunner.exe` and `latest.json`. Write a few lines of notes and **Publish**.
- [ ] Vercel: set `NEXT_PUBLIC_DOWNLOAD_URL` = `https://github.com/architaggarwal24/apex-releases/releases/latest`
      and redeploy. The button now says "Download for Windows".
- [ ] In the app, Settings > Applying > Where it runs: the ApexRunner download link is
      `https://github.com/architaggarwal24/apex-releases/releases/latest/download/ApexRunner.exe`.

## 7. Try it as a stranger would

On a Windows user account that has never had Apex (or a fresh VM):

- [ ] Download from the website and install. Windows SmartScreen says "Windows protected your PC"
      because the installer is not code-signed: **More info > Run anyway**.
- [ ] Apex opens, shows "Starting Apex", then the sign-in screen. Create the local account.
- [ ] Settings > You & alerts > Apex account & sync: sign in with the website account, **Sync now**.
      The website dashboard shows the computer and the profile summary.
- [ ] Remove synced data, then delete the test account, from the dashboard.
- [ ] Later: tag `v0.1.1` (after bumping the version) and check the installed copy offers the update.

## Later, when it is worth paying for

- **Code signing** (removes the SmartScreen warning): Azure Trusted Signing, about USD 10 a month.
  Setup is in `desktop/README.md`.
- **A paid email sender** once you outgrow the free tier of the one you picked in step 2.
