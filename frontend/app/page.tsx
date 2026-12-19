import Link from "next/link"
import { ArrowRight, LockKeyhole, ShieldCheck } from "lucide-react"
import Scene from "../components/Scene"

export default function Home() {
  return <>
    <a className="skip" href="#main">Skip to content</a>
    <header className="site-top">
      <div className="wrap nav">
        <Link className="brand" href="/">Find<b>Kin</b></Link>
        <nav aria-label="Primary"><Link href="/demo">Gallery demo</Link></nav>
      </div>
    </header>
    <div className="home-pattern" aria-hidden="true" />
    <main id="main" className="wrap home">
      <section className="hero">
        <div className="hero-copy">
          <div className="eyebrow"><ShieldCheck /> Public research showcase</div>
          <h1>Help someone<em>find their way home.</em></h1>
          <p>FindKin studies how to compare authorized photos taken years apart. The public gallery shows how users can prepare a query photo and a temporary collection.</p>
          <div className="actions">
            <Link className="button" href="/demo">Open the gallery <ArrowRight /></Link>
          </div>
          <small className="subtle"><LockKeyhole /> Local gallery photos stay on this computer. Case reporting is not part of the public demo.</small>
        </div>
        <Scene />
      </section>
    </main>
  </>
}
