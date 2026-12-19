import {Phone} from "lucide-react"

// Public guidance stays available even when the API is offline.
export default function FinderHelp(){
 return <section className="notice finder-help" aria-label="Immediate help" lang="en">
  <strong>Found a child alone?</strong>
  <p>Call the local police now. FindKin cannot send help. Do not wait for a search result or a callback.</p>
  <div className="row">
   <a className="button" href="tel:15"><Phone size={17} aria-hidden="true"/>Call Pakistan Police (15)</a>
   <small>Outside Pakistan, call your local emergency number.</small>
  </div>
  <p>If safe, stay nearby in a public place. Do not take the child home, restrain them or hand them to anyone whose identity the police have not verified.</p>
  <details><summary>What should I tell the police?</summary>
   <p>I found a child alone. I am at [location]. Where should I wait? Who can come to help?</p>
   <p>Tell the police if you cannot stay or the child is hurt. Share your location privately. Do not post photos or locations online.</p>
   <p>To report a missing child in Pakistan, call <a href="tel:1099">ZARRA (1099)</a>.</p>
  </details>
  <small>Only call these numbers for real incidents.</small>
 </section>
}
