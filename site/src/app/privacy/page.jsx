import Legal, { Contact } from '@/components/Legal'
import { SITE } from '@/lib/site'

export const metadata = { title: 'Privacy policy' }

export default function Page() {
  return (
    <Legal title="Privacy policy">
      <p>This policy explains what personal data Apex handles, where it is kept and what your choices are. Apex has two parts:
        the <b>desktop app</b>, which runs on your own computer, and this <b>website</b>, where you can create an account.
        {` ${SITE.publisher}`} is responsible for the website and the account service (the "data fiduciary" under India's Digital
        Personal Data Protection Act, 2023).</p>

      <h2>The desktop app keeps your data on your computer</h2>
      <p>Everything the app needs to search and apply is stored locally, on the computer where you install it, and is not sent to us:
        your profile, resumes, saved answers, the applications you track, screenshots of filled forms, job-site logins and your AI
        provider key. Keys and saved logins are encrypted on disk.</p>
      <p>When you use the app, it sends data directly to services <b>you</b> choose and configure, under their own terms and
        privacy policies: the AI provider whose key you enter (for example Anthropic, OpenAI, Google, NVIDIA or OpenRouter), the job sites
        and company application forms it fills in, and, if you set them up, your e-mail server or Telegram for notifications.
        We do not receive or see that traffic.</p>

      <h2>What we collect for an account</h2>
      <ul>
        <li><b>Account details</b>: your email address, an optional display name, and a password, which is stored only as a salted hash by our authentication provider.</li>
        <li><b>Synced data, only if you sign in from the desktop app and sync</b>: a profile summary (your name, email, phone, LinkedIn, GitHub and
          portfolio links, city, state and country, current role, years of experience, and your highest degree, its field, university and graduation year),
          and for each application its role, company, location, source, stage, fit score and dates, plus your computer's name and app version.</li>
        <li><b>Technical logs</b> our hosting and authentication providers keep to run and secure the service, such as IP address, browser type and request times.</li>
      </ul>
      <p className="callout">We never collect, through the account or sync: your AI keys, passwords for job sites, browser cookies, resumes, cover letters,
        screenshots, the answers you type into applications, your date of birth, gender, nationality, salary or notice period, your marks and scores,
        or your answers about work authorization, visa sponsorship, veteran status, disability or ethnicity.</p>

      <h2>Why we use it</h2>
      <ul>
        <li>To create and secure your account and let you sign in (performance of our agreement with you).</li>
        <li>To show your synced job search on your dashboard (your consent, given when you sign in and sync from the app; you can withdraw it at any time).</li>
        <li>To send account emails such as confirmation and password reset. We do not send marketing email without asking first.</li>
        <li>To keep the service secure and meet legal obligations.</li>
      </ul>
      <p>We do not sell your data, use it for advertising, or use it to train AI models.</p>

      <h2>Who processes it for us</h2>
      <p>The account service runs on Supabase (authentication and database) and the website is served by a static hosting provider. They process data
        only on our instructions. Data may be stored or processed outside India; where it is, we rely on the safeguards those providers offer and the
        transfers permitted under applicable law.</p>

      <h2>How long we keep it</h2>
      <p>Account and synced data are kept while your account exists. Synced data you remove from the dashboard is deleted at once. When you delete your
        account, the account and everything synced to it are deleted immediately from the live database; provider backups expire on their normal cycle,
        typically within 30 days.</p>

      <h2>Your choices and rights</h2>
      <ul>
        <li><b>Stop syncing</b>: sign out in the desktop app (Settings › You &amp; alerts › Apex account &amp; sync).</li>
        <li><b>See your data</b>: the dashboard shows everything synced. Ask us for a copy at any time.</li>
        <li><b>Correct or erase it</b>: edit it in the app and sync again, remove synced data from the dashboard, or delete your account there.</li>
        <li><b>Withdraw consent, raise a grievance or nominate someone</b> to act for you, as provided by the DPDP Act, by writing to <Contact />.
          We aim to reply within 30 days. If you are not satisfied, you may complain to the Data Protection Board of India.</li>
      </ul>

      <h2>Children</h2>
      <p>Apex is meant for people looking for work and is not intended for anyone under 18. We do not knowingly create accounts for children.</p>

      <h2>Security</h2>
      <p>Each account can read and write only its own rows (row-level security). Connections use HTTPS. No system is perfectly secure; if we learn of a
        breach that affects you, we will tell you and the authorities as the law requires.</p>

      <h2>Changes and contact</h2>
      <p>If we change this policy in a way that matters, we will update the date above and tell account holders by email before it takes effect.
        Questions or requests: <Contact />.</p>
    </Legal>
  )
}
