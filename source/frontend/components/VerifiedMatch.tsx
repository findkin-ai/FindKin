import {useEffect, useState} from "react"
import {ArrowRight, PhoneCall, ShieldCheck} from "lucide-react"
import {api, retryDelay, Row} from "../services/api"
import {useUpdates} from "../services/live"
import {Button} from "./ui/button"

type Release = {
 report_id:string
 status:"VERIFIED"
 release_ref:string
 contact_requested:boolean
 message:string
 summary:Row
}
type Dashboard = {version:string,matches?:Release[]}

function ContactAuthority({id,reference,requested}:{id:string,reference:string,requested:boolean}){
 const [sent,mark]=useState(false),[busy,wait]=useState(false),[error,fail]=useState("")
 async function contact(){
  wait(true);fail("")
  try{
   const reply=await api("/reports/"+id+"/request-contact",{release_ref:reference})
   mark(reply.contact_requested===true)
  }catch(e:any){fail(e.message)}
  finally{wait(false)}
 }
 return <div className="match-contact">
  <div><strong>Contact the reviewing Authority</strong>
   <p>Request a call through FindKin and keep your phone available. This request does not dispatch emergency help.</p>
  </div>
  {sent||requested?<strong className="teal" role="status">Contact request sent</strong>:
   <Button type="button" disabled={busy} onClick={contact}><PhoneCall size={17}/>{busy?"Sending...":"Request a call"}</Button>}
  {error&&<p role="alert" className="error">{error}</p>}
 </div>
}

export function VerifiedMatchDetails({id,update,href}:{id:string,update:Row,href?:string}){
 if(update.status!=="VERIFIED"||!update.summary)return null
 const s=update.summary, found=update.report_type==="MISSING"
 const facts=[
  [s.full_name?"Full name":"Approved name",s.full_name??s.display_name],
  ["Gender",s.gender==="FEMALE"?"Female":s.gender==="MALE"?"Male":null],
  [found?"Age when found (years)":"Age when missing (years)",s.age_at_event],
  ["Missing date and time",s.missing_when],
  ["Found date and time",s.found_when],
  [found?"General found location":"General missing location",s.area],
  ["Clothing description",s.clothing],
  ["Distinguishing marks",s.distinguishing_marks],
  ["Case description",s.details]
 ].filter(([,value])=>value!=null)
 return <section className="card verified-match" aria-label="Verified Match Details">
  <div className="match-heading">
   <h2>Verified Match Details</h2>
   <span className="match-status"><ShieldCheck size={18} aria-hidden="true"/>Verified by Authority</span>
  </div>
  <div><p>{update.message}</p><p className="subtle">Only cleared information is shown. This does not authorize a handover.</p></div>
  <dl>{facts.map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
  <ContactAuthority key={update.release_ref} id={id} reference={update.release_ref} requested={update.contact_requested}/>
  {href&&<a className="match-report" href={href}>Open my {found?"missing":"found"} report {id.slice(0,8)} <ArrowRight size={16}/></a>}
 </section>
}

export function VerifiedMatches({root}:{root:string}){
 const change=useUpdates()
 const [matches,show]=useState<Release[]>([]),[error,fail]=useState("")
 useEffect(()=>{
  let active=true, version="",generation=0,attempt=0,timer:ReturnType<typeof setTimeout>
  function clear(){
   generation++;clearTimeout(timer);version="";show([])
  }
  async function refresh(){
   const token=++generation
   try{
    const result=await api<Dashboard>("/reports/me/verified-matches"+(version?"?since="+version:""))
    if(!active||token!==generation)return
    if(result.matches)show(result.matches)
    version=result.version;attempt=0;fail("")
    timer=setTimeout(refresh,5000)
   }catch(e:any){
    if(!active||token!==generation)return
    clear()
    fail(e.temporary?"Verified details are temporarily unavailable. We will check again automatically.":e.message)
    if(e.temporary)timer=setTimeout(refresh,retryDelay(e,attempt++))
   }
  }
  function resume(){
   clear()
   if(!document.hidden)refresh()
  }
  function restore(e:PageTransitionEvent){if(e.persisted)resume()}
  document.addEventListener("visibilitychange",resume)
  window.addEventListener("pagehide",clear)
  window.addEventListener("pageshow",restore)
  if(!document.hidden)refresh()
  return ()=>{
   active=false;generation++;clearTimeout(timer)
   document.removeEventListener("visibilitychange",resume)
   window.removeEventListener("pagehide",clear)
   window.removeEventListener("pageshow",restore)
  }
 },[change])
 return <div aria-live="polite" aria-relevant="additions" className="match-list">
  {error&&<p className="error" role="status">{error}</p>}
  {matches.map(item=><VerifiedMatchDetails key={item.report_id} id={item.report_id}
   update={item} href={root+"/reports/"+item.report_id}/>)}
 </div>
}
