import Link from 'next/link'
import Legal, { Contact } from '@/components/Legal'
import { SITE } from '@/lib/site'

export const metadata = { title: 'Terms of service' }

export default function Page() {
  return (
    <Legal title="Terms of service">
      <p>These terms cover your use of this website and an Apex account ("the service"), offered by {SITE.publisher}. Using the desktop app is
        also covered by the <Link href="/eula/">licence agreement</Link>. By creating an account you agree to both.</p>

      <h2>Your account</h2>
      <ul>
        <li>You must be at least 18 and give a real email address you control.</li>
        <li>Keep your password to yourself. You are responsible for what happens under your account.</li>
        <li>You can delete your account from the dashboard at any time.</li>
      </ul>

      <h2>What Apex does, and what you remain responsible for</h2>
      <p>Apex helps you find and fill in job applications. It stops for your review before submitting unless you turn on automatic submission yourself.
        Whatever is submitted is submitted in your name: check what you send, make sure it is true, and correct anything the AI drafted.
        Apex does not guarantee any interview, offer or outcome.</p>
      <p>Job sites have their own terms, and some prohibit automated access or applications. You are responsible for following the terms of every site
        you use Apex with. Keep daily limits modest and use assist mode where a site requires you to apply yourself. Accounts on those sites can be
        restricted by their operators, and we are not responsible for that.</p>
      <p>AI providers you connect are third parties. Their terms, pricing and data handling apply to what Apex sends them with your key.</p>

      <h2>Acceptable use</h2>
      <ul>
        <li>Do not use Apex to submit false information, impersonate someone else, or apply on another person's behalf without their permission.</li>
        <li>Do not try to access other people's accounts or data, overload the service, or get around its security.</li>
        <li>Do not resell, sublicense or offer the service to others without our written agreement.</li>
      </ul>

      <h2>The service as it is</h2>
      <p>The service is provided "as is" and "as available". We work to keep it running and secure but do not promise it will be uninterrupted or
        error-free, and we may change or stop features. To the extent the law allows, our total liability for any claim about the service is limited
        to the amount you paid us for it in the 12 months before the claim, or ₹1,000 if you paid nothing. We are not liable for indirect or
        consequential losses, including lost opportunities, lost earnings, or actions taken by job sites or employers.</p>

      <h2>Ending your use</h2>
      <p>You may stop at any time. We may suspend or close an account that breaks these terms or puts the service or others at risk, and will tell you
        why unless the law prevents it.</p>

      <h2>Changes, law and disputes</h2>
      <p>We may update these terms. If a change matters, we will give account holders notice by email before it takes effect. These terms are governed
        by the laws of India, and the courts of India have jurisdiction, without affecting any rights you have as a consumer where you live.</p>
      <p>Questions: <Contact />.</p>
    </Legal>
  )
}
