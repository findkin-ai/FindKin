import {Users,Check,ShieldCheck} from "lucide-react"
import {Row} from "../services/api"
import {Button} from "./ui/button"

export function Team({names}:{names:string[]}){
 if(!names?.length)return null
 return <div className="handling" aria-live="polite"><Users size={17}/><span>
  <strong>Reviewing this report</strong> {names.join(" | ")}
 </span></div>
}

export function Participation({data,join}:{data:Row,join:()=>void}){
 if(!data.reports.length)return null
 const ready=data.reports.some((r:Row)=>r.can_acknowledge)
 return <section className="card collaboration"><div>
  <strong>Case team</strong>
 </div>{ready?<Button onClick={join}><Users size={17}/>Accept Case</Button>:
 data.reports.some((r:Row)=>r.acknowledged)&&<strong className="handling"><Check size={17}/>Participating</strong>}</section>
}

export function Recovery({rows,verified}:{rows:Row[],verified:boolean}){
 if(!rows.length&&!verified)return null
 return <section className="card stack">
 {verified&&<div className="notice"><strong><ShieldCheck size={18}/> Coordinate safe recovery</strong>
 <p>Contact the Reporter and Finder separately. Email is verified. Check the contact log and confirm who answers each callback before discussing the case. Confirm identity, relationship and safety independently before any handover.</p></div>}
 {rows.length>0&&<><h2>Recent contact attempts</h2>
 {rows.map((r,i)=><div key={i}><strong>{r.organization}</strong> &middot; {r.outcome.toLowerCase().replaceAll("_"," ")}
 <p className="subtle">{new Date(r.recorded_at).toLocaleString()} &middot; Report {r.report_id.slice(0,8)}</p></div>)}</>}
 </section>
}
