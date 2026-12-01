import Link from 'next/link'
import Legal, { Contact } from '@/components/Legal'
import { SITE } from '@/lib/site'

export const metadata = { title: 'Licence agreement' }

export default function Page() {
  return (
    <Legal title="End user licence agreement">
      <p>This agreement is between you and {SITE.publisher} ("we") for the {SITE.product} desktop software, including the local runner and any
        updates ("the software"). By installing or using the software, you accept it. If you do not accept it, do not install or use the software.</p>

      <h2>Licence</h2>
      <p>We grant you a personal, non-exclusive, non-transferable, revocable licence to install and use the software on computers you own or control,
        for your own job search. The software is licensed, not sold. We and our licensors keep all rights not expressly granted.</p>

      <h2>Restrictions</h2>
      <ul>
        <li>Do not copy, modify, or distribute the software, or make it available to others, except as this agreement allows.</li>
        <li>Do not reverse engineer, decompile or disassemble the software, except to the extent the law allows despite this restriction.</li>
        <li>Do not remove or change any notices of ownership or licence.</li>
        <li>Do not use the software to break the law or the terms of the websites it interacts with.</li>
      </ul>

      <h2>Your data and third-party services</h2>
      <p>The software stores your data on your computer. It connects to AI providers, job sites and other services that you configure, under
        their terms. See the <Link href="/privacy/">privacy policy</Link> for what the optional account sync sends.</p>

      <h2>Open-source components</h2>
      <p>The software includes open-source components under their own licences, listed on the <Link href="/licenses/">open-source licences</Link> page.
        Nothing in this agreement limits your rights under those licences for those components.</p>

      <h2>Updates</h2>
      <p>We may offer updates. Some may be needed to keep using the account features. This agreement covers updates unless they come with their own terms.</p>

      <h2>Disclaimer and limitation of liability</h2>
      <p>The software is provided "as is", without warranties of any kind, express or implied, including merchantability, fitness for a particular
        purpose and non-infringement. You are responsible for the applications you submit and for reviewing what the software fills in. To the extent
        the law allows, we are not liable for indirect, incidental or consequential damages, lost opportunities or lost data, and our total liability
        is limited to the amount you paid for the software, or ₹1,000 if you paid nothing.</p>

      <h2>Termination</h2>
      <p>This licence ends automatically if you break this agreement. On termination, stop using the software and delete it. The sections on
        restrictions, disclaimers and liability continue to apply.</p>

      <h2>Governing law</h2>
      <p>This agreement is governed by the laws of India, and the courts of India have jurisdiction.</p>
      <p>Questions about this agreement: <Contact />.</p>
    </Legal>
  )
}
