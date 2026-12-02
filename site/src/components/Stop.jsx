'use client'
// Act three: everything stops on one button. The buttons work, and say plainly that this
// page sends nothing; in Apex, Approve is the moment an application goes out.
import { useState } from 'react'

const SAID = {
  approve: 'Approved. In Apex, this is the moment it sends. This page sent nothing.',
  edit: 'In Apex, Edit opens the flagged answer so you can change it before anything is sent.',
  skip: 'Skipped. In Apex, the role moves to your archive and nothing is sent.',
}

export default function Stop() {
  const [did, setDid] = useState(null)
  return (
    <section id="stop" className="act-stop" aria-labelledby="stop-h">
      <div className="stop-in grid12">
        <div className="say">
          <h2 id="stop-h">And then it stops.</h2>
          <p>Nothing is sent until you press Approve. Auto-submit stays off unless you turn it on.</p>
        </div>
        <div className={`ask${did ? ` did-${did}` : ''}`} role="group" aria-labelledby="ask-h">
          <p className="ask-k">Ready to send</p>
          <p id="ask-h" className="ask-h">Backend Engineer at Brightwell</p>
          <p className="ask-sum">8 fields filled: 7 from your answers, 1 written by Apex and flagged.</p>
          <blockquote className="ask-q">
            <p className="ask-ql">Why do you want to join Brightwell?</p>
            <p>I have spent four years building payment APIs in Python, and Brightwell&apos;s work on reliable services is the kind of engineering I want to do next.</p>
          </blockquote>
          <div className="ask-do">
            <button type="button" className="btn primary lg" aria-pressed={did === 'approve'} onClick={() => setDid('approve')}>
              {did === 'approve' ? 'Approved' : 'Approve'}</button>
            <button type="button" className="btn lg" onClick={() => setDid('edit')}>Edit</button>
            <button type="button" className="btn ghost lg" onClick={() => setDid('skip')}>Skip</button>
          </div>
          <p className="ask-said" role="status">{did ? SAID[did] : ''}</p>
        </div>
      </div>
    </section>
  )
}
