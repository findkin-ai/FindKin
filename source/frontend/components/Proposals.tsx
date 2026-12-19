import {useState} from "react"
import {ChevronDown, ShieldCheck} from "lucide-react"
import {base,form,Row} from "../services/api"
import {useLiveData} from "../services/live"
import {Evidence} from "./Photos"

function ReviewEvidence({path}:{path:string}){
 const {data,error}=useLiveData(path)
 if(error)return <p role="alert" className="error">Evidence is unavailable. Check the current review and your access.</p>
 if(!data)return <p role="status">Checking access...</p>
 const contact=data.contact
 return <div className="stack">
  <dl>
   <div><dt>{data.report_type==="FOUND"?"Found location":"Last known location"}</dt><dd>{data.location||"Unknown"}</dd></div>
   <div><dt>Report contact</dt><dd>{contact?contact.name:"Unavailable"}</dd></div>
   {contact&&<><div><dt>Callback number (self-reported)</dt><dd><a href={"tel:"+contact.phone}>{contact.phone}</a></dd></div>
   <div><dt>Email</dt><dd><a href={"mailto:"+contact.email}>{contact.email}</a></dd></div></>}
  </dl>
  {data.photos.length?<Evidence key={data.photos.map((p:Row)=>p.image_id).join()} report={data}/>:
    <small>No review photos available.</small>}
 </div>
}

function Proposal({item,admin,path}:{item:Row,admin:boolean,path:string}){
 const [open,show]=useState(false)
 const rule=item.scoring
 const target=(admin?"/admin":"/authority")+"/cases/"+item.case_id
 return <article className="proposal stack">
  <div className="row">
   <strong>{rule?"Rank "+item.rank:"Manual proposal"}</strong>
   <span>{item.kind==="RECOVERY"?"Possible recovery":"Possible duplicate"}</span>
   <a className="link" href={target}>Open case {item.case_id.slice(0,8)}</a>
  </div>
  {rule&&<div>
   <strong>{rule.label} {item.similarity.toFixed(6)}</strong>
   <p className="subtle">Threshold {rule.higher_is_better?"at least":"at most"} {item.threshold} &middot; Model {item.model}</p>
   <small>This score measures a comparison. It cannot confirm identity.</small>
  </div>}
  {!admin&&<>
   <button className="link" type="button" aria-expanded={open} onClick={()=>show(!open)}>
    <ChevronDown size={16}/> {open?"Hide evidence":"Review evidence and contact"}
   </button>
   {open&&<ReviewEvidence path={path+"/candidates/"+item.match_id+"/evidence"}/>}
  </>}
 </article>
}

export default function Proposals({links,admin,path}:{links:Row[],admin:boolean,path:string}){
 return <section className="card stack" id="proposals"><h2>Proposed links</h2>
  {!links.length?<p>No current proposals. New links will appear here for independent review.</p>:<>
   <small><ShieldCheck size={15}/> Private review only. Check evidence independently before making a decision.</small>
   {links.map(item=><Proposal key={item.match_id} item={item} path={path} admin={admin}/>)}
  </>}
 </section>
}

type Save=(url:string,body:Row)=>Promise<boolean>
function Side({side,act}:{side:Row,act:Save}){
 const missing=side.report_type==="MISSING"
 const who=missing?"Reporter":"Finder"
 const [large,zoom]=useState(""),[failed,mark]=useState(false)
 const path="/authority/cases/"+side.case_id
 const photos:Row[]=side.photos
 return <section className="match-side">
  <header><strong>{missing?"Missing":"Found"}</strong><small>{photos.length} {photos.length===1?"photo":"photos"}</small></header>
  <div className="match-photos">{photos.map((p,i)=>
   <button type="button" key={p.image_id} onClick={()=>zoom(large===p.image_id?"":p.image_id)}
    aria-pressed={large===p.image_id}>
    <img alt={who+" photo "+(i+1)} src={base+"/media/"+p.image_id+"?thumb=true"} crossOrigin="use-credentials" onError={()=>mark(true)}/>
   </button>)}</div>
  {large&&<button className="match-zoom" aria-label="Close enlarged photo" onClick={()=>zoom("")}>
   <img src={base+"/media/"+large} crossOrigin="use-credentials" alt="Enlarged evidence"/>
  </button>}
  {failed&&<small role="alert">Photo unavailable. Reopen this review.</small>}
  {side.reviewed?<small className="teal">{photos.length>1?"Set reviewed":"Single photo"}</small>:
   <form className="stack" onSubmit={e=>{
    e.preventDefault()
    act(path+"/reports/"+side.report_id+"/photo-review",{action:"REVIEWED",revision:side.revision,
     image_ids:photos.map(p=>p.image_id),checked:true})
   }}>
    <label className="check"><input required type="checkbox"/>I checked every photo for the same person.</label>
    <button type="submit" className="button small outline" disabled={failed}>Mark set reviewed</button>
   </form>}
  <div><small>{side.location}</small></div>
  {side.contact&&<div className="row">
   <a href={"tel:"+side.contact.phone}>Call {who}</a>
   <a href={"mailto:"+side.contact.email}>Email</a>
  </div>}
  <details><summary>Contact log</summary>
   {side.contacts.map((c:Row,i:number)=><small key={i}>{new Date(c.recorded_at).toLocaleString()} &middot; {c.outcome}</small>)}
   <form className="stack" onSubmit={e=>act(path+"/contact",{...form(e),report_id:side.report_id})}>
    <label>Channel<select name="channel"><option>PHONE</option><option>EMAIL</option><option>IN_PERSON</option></select></label>
    <label>Outcome<select name="outcome"><option>ATTEMPTED</option><option>REACHED</option><option>FOLLOW_UP</option></select></label>
    <button className="button small outline">Log contact</button>
   </form>
  </details>
  <a href={path+"#report-details"} className="link">Report details</a>
 </section>
}

function Compare({item,path,act}:{item:Row,path:string,act:Save}){
 const {data,error}=useLiveData(path+"/candidates/"+item.match_id+"/evidence")
 const [decision,choose]=useState("")
 if(error)return <p role="alert">This comparison is unavailable. Reopen the queue.</p>
 if(!data||data.match_id!==item.match_id)return <p role="status">Loading photos...</p>
 const ready=data.sides.every((s:Row)=>s.reviewed)
 return <>
  <div className="compare-grid">{data.sides.map((s:Row)=>
   <Side key={s.report_id+s.revision} side={s} act={act}/>)}</div>
  <form className="stack" onSubmit={e=>{
   const v=form(e)
   act(path+"/decisions",{decision:v.decision,match_id:item.match_id,notes:v.notes,
    independently_checked:v.checked==="on",is_child:v.child?v.child==="yes":null})
  }}>
   <label>Decision for rank {item.rank}<select name="decision" required value={decision} onChange={e=>choose(e.target.value)}>
    <option value="">Choose a decision</option><option value="REJECTED">Reject match</option>
    <option value="INSUFFICIENT_EVIDENCE">Insufficient evidence</option>
    <option value="VERIFIED" disabled={!ready}>{ready?"Verify and link":"Review both photo sets to verify"}</option>
   </select></label>
   {decision&&<>
    {decision==="VERIFIED"&&<>
     <label>Child at event?<select name="child" required><option value="">Choose</option><option value="yes">Yes</option><option value="no">No</option></select></label>
     <label className="check"><input name="checked" type="checkbox" required/>I independently verified identity, relationship and supporting evidence.</label>
    </>}
    <label>Evidence (omit personal identifiers)<textarea name="notes" required minLength={10} maxLength={800}/></label>
    <button className="button" disabled={decision==="VERIFIED"&&!ready}>Record review</button>
   </>}
  </form>
 </>
}

export function Comparison({links,path,act}:{links:Row[],path:string,act:Save}){
 const [selected,choose]=useState("")
 const current=links.find(l=>l.match_id===selected)??links[0]
 if(!current)return null
 return <section className="card stack" id="proposals">
  <div><h2>Possible {links.length===1?"match":"matches"}</h2>
   <small>Cosine similarity ranks leads. Verify identity independently.</small></div>
  <div className="match-ranks" aria-label="Ranked matches">{links.map(l=>
   <button type="button" key={l.match_id} onClick={()=>choose(l.match_id)} aria-pressed={current.match_id===l.match_id}>
    #{l.rank} &middot; {l.similarity.toFixed(3)}
   </button>)}</div>
  <Compare key={current.match_id} item={current} path={path} act={act}/>
 </section>
}
