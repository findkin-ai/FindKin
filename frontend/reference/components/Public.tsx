import {PhoneField} from "./PhoneField"
import {useEffect,useState} from "react"
import {ArrowRight,ShieldCheck,FileSearch,MapPin,FolderOpen,ChevronRight,UserRound,IdCard,KeyRound,LockKeyhole,Mail} from "lucide-react"
import {useLiveData as useData,refreshViews,useUpdates} from "../services/live"
import {Inbox} from "./Inbox"
import {date,time,fmt,Heading,Empty,Facts,Modal,Segments,Pages,useRecords} from "./DeskUI"
import {Team} from "./Coordination"
import {Account,api,form,key,Row,retryDelay} from "../services/api"
import {finalize,complete,dateFields,dateMaximum} from "../lib/photos.mjs"
import Callback from "./Callback"
import FinderHelp from "./FinderHelp"
import {VerifiedMatchDetails,VerifiedMatches} from "./VerifiedMatch"
import {usePhotoSet} from "./usePhotoSet"
import {Evidence,Item,Photos,Supplement} from "./Photos"
import {Button} from "./ui/button"

export function Feedback({error}:{error:string}){return error?<p className="error" role="alert">{error}</p>:null}
export function ContactFields({user,officer=false}:{user?:Account,officer?:boolean}){
 return <><label>{officer?"Officer name":"Your full name"}<input autoComplete="name" name="full_name" required maxLength={150} defaultValue={user?.full_name}/></label>
 <label>Email<input type="email" name="email" required defaultValue={user?.email} autoComplete="email"/></label>
 <PhoneField value={user?.phone_number}/></>
}
export function PublicDesk({user}:{user:Account}){
 const [page,set]=useState(0),[message,show]=useState(""),[editing,edit]=useState(false),[type,choose]=useState("all")
 const {all,error,loading,more,load,busy}=useRecords("/reports/me")
 const rows=all.filter(r=>type==="all"||r.report_type===type)
 const current=Math.min(page,Math.max(0,Math.ceil(rows.length/8)-1))
 return <main id="main" className="wrap desk user-desk">
 <Heading title="My reports"><button className="button small outline" onClick={()=>edit(true)}><UserRound size={15}/>My profile</button></Heading>
 <div className="report-choices">
  <a href="/reporter/new"><FileSearch/><div><strong>Report Missing Person</strong><small>1 to 5 photos</small></div><ChevronRight/></a>
  <a href="/finder/new"><MapPin/><div><strong>Report Found Person</strong><small>1 to 5 photos</small></div><ChevronRight/></a>
 </div>
 <VerifiedMatches root="/user"/>
 <div className="user-grid"><section className="board submissions">
 <div className="board-head"><h2>Submissions</h2><Segments labels={{all:"All",MISSING:"Missing",FOUND:"Found"}} value={type} set={v=>{choose(v);set(0);if(v!=="all"&&more)load(true)}}/></div>
 <Feedback error={error}/>
 {loading?<p>Loading...</p>:!rows.length&&<Empty>{busy?"Loading...":"No reports here yet"}</Empty>}
 {rows.slice(current*8,current*8+8).map(r=><a className="submission" key={r.report_id} href={"/user/reports/"+r.report_id}>
 <span className={"stamp "+(r.report_type==="FOUND"?"tint0":"tint1")}>{r.report_type==="FOUND"?<MapPin size={17}/>:<FileSearch size={17}/>}</span>
 <div><strong>{r.report_type==="FOUND"?"Found person":"Missing person"}</strong><small>{date(r.created_at)} &middot; #{r.report_id.slice(0,8)}</small></div>
 <b>{updateTitles[r.status]??fmt(r.status)}</b><ChevronRight size={16}/></a>)}
 {(rows.length>8||more)&&<Pages page={current} set={n=>{set(n);if((n+1)*8>rows.length&&more)load()}} size={8} count={rows.length} more={more}/>}
 </section>
 <Inbox compact/></div>
 {editing&&<Modal title="My profile" close={()=>edit(false)}>
 <form className="stack" onSubmit={async e=>{try{await api("/users/me",form(e),"PATCH");location.reload()}catch(e:any){show(e.message)}}}>
 <ContactFields user={user}/><small>Email changes require a new code.</small><Feedback error={message}/><Button>Save changes</Button></form></Modal>}
 </main>
}
export function Pager({page,set,next}:{page:number,set:(n:number)=>void,next:boolean}){
 return page||next?<div className="row"><button disabled={!page} className="link" onClick={()=>set(page-1)}>Previous</button>Page {page+1}<button disabled={!next} className="link" onClick={()=>set(page+1)}>Next</button></div>:null
}
export function ReportView({report:r,purpose="",staff=false,owner=false}:{report:Row,purpose?:string,staff?:boolean,owner?:boolean}){
 const [section,select]=useState("details")
 const when=r.event_datetime
 const contact=r.contact
 const choices:Record<string,string>={details:"Details",photos:"Photos ("+r.photos.length+")"}
 if(contact)choices.contact="Contact"
 return <section className="board report-view">
 <div className="board-head">
 <div><h2>{r.full_name||fmt(r.report_type)+" person"}</h2><small>{fmt(r.report_type)} &middot; #{r.report_id.slice(0,8)}</small></div>
 <Segments labels={choices} value={section} set={select}/></div>
 <div className="report-pane" key={section}>
 {section==="details"&&<Facts data={{
  location:r.event_location,date:when?r.event_time_precision==="EXACT"?date(when)+" "+time(when):when.slice(0,10):"Unknown",
  date_precision:r.event_time_precision==="APPROXIMATE"?"Approximate":null,
  gender:r.gender&&fmt(r.gender),age:r.age_at_event,child:r.is_child,relationship:r.relationship,
  clothing:r.clothing_description,marks:r.distinguishing_marks,description:r.additional_details,
  processing:r.processing&&fmt(r.processing),error:r.error&&fmt(r.error),intake:r.manual?"Details only":null}}/>}
 {section==="photos"&&(r.photos.length?<Evidence report={r} purpose={purpose}/>:<Empty>No photos available</Empty>)}
 {section==="contact"&&contact&&<><Facts data={{name:contact.name,phone:contact.phone,email:contact.email}}/>
 {staff&&<div className="line"><a className="button outline small" href={"tel:"+contact.phone}>Call {r.report_type==="FOUND"?"Finder":"Reporter"}</a>
 <a className="link" href={"mailto:"+contact.email}>Email</a></div>}</>}
 </div>
 {r.guidance&&<p className="notice" role="status">{r.guidance}</p>}
 {(staff||(owner&&r.report_type!=="FOUND"))&&r.status!=="CLOSED"&&<Supplement report={r} staff={staff}/>}</section>
}
const updateTitles:Record<string,string>={
 WITHDRAWAL:"Withdrawal requested",MANUAL:"Manual review",CHECKING:"Checking photos...",
 UNAVAILABLE:"Search unavailable",DETAILS_ONLY:"Details received",REVIEW:"Review pending",
 COMPLETE_PHOTOS:"More photos optional",SAVED:"Saved",POSSIBLE_MATCH:"Similar photo found. Await callback.",
 PENDING:"In progress",MORE_PHOTOS:"More photos requested",NO_CONFIRMED_MATCH:"No confirmed match"
}
function SearchResult({r}:{r:Row}){
 const update=r.update
 if(!update)return <p>{r.status==="CLOSED"?"Report closed.":"Report saved."}</p>
 if(update.status==="VERIFIED")return <VerifiedMatchDetails id={r.report_id} update={update}/>
 if(update.status==="POSSIBLE_MATCH")return <section className="match-result" role="status">
  <ShieldCheck size={24}/><div><h2>We found a similar photo</h2><p>Please wait for a callback.</p></div>
 </section>
 const state=update.stage??update.status
 const notice:Record<string,string>={
  COMPLETE_PHOTOS:"No match yet.",SAVED:update.message,CHECKING:"Checking photos...",
  UNAVAILABLE:"Search unavailable. Check your photos.",WITHDRAWAL:"Automatic search stopped.",
  DETAILS_ONLY:"Details saved for manual review.",MANUAL:"Saved for manual review."
 }
 return <>
  <div role="status" className="notice">{notice[state]??updateTitles[state]??"Review pending"}</div>
  {r.report_type==="FOUND"&&<Supplement report={r}/>}
  {r.authorities?.length>0&&<Team names={r.authorities}/>}
  {state!=="CHECKING"&&state!=="WITHDRAWAL"&&<Callback report={r}/>}
 </>
}
function useOwnReport(id:string){
 const change=useUpdates()
 const [data,load]=useState<Row>(),[error,fail]=useState(""),[attempt,retry]=useState(0)
 useEffect(()=>{
  let active=true,failures=0,timer:ReturnType<typeof setTimeout>
  async function refresh(){
   try{
    const current=await api("/reports/me/"+id)
    if(!active)return
    load(current);fail("");failures=0
    if(current.status!=="CLOSED")timer=setTimeout(refresh,current.update?.checking?2000:5000)
   }catch(e:any){
    if(!active)return
    load(undefined)
    if(e.temporary){
     fail("Report status is temporarily unavailable. We will check again automatically.")
     timer=setTimeout(refresh,retryDelay(e,failures++))
    }else fail(e.message)
   }
  }
  refresh()
  return ()=>{active=false;clearTimeout(timer)}
 },[id,attempt,change])
 const problem=error&&<div className="stack"><Feedback error={error}/>
 <button className="link" type="button" onClick={()=>{fail("");retry(v=>v+1)}}>Check again</button></div>
 return {data,error,problem}
}
function LiveReceipt({id}:{id:string}){
 const {data,problem}=useOwnReport(id)
 return <>{problem}{data?<SearchResult r={data}/>:!problem&&<p role="status">Checking your report...</p>}</>
}
export function OwnReport({user,id}:{user:Account,id:string}){
 const {data,problem}=useOwnReport(id)
 const [msg,show]=useState("")
 return <main id="main" className="wrap narrow desk"><a href={"/"+user.role.toLowerCase()}>&larr; My reports</a>
 <h1>{data?.report_type==="FOUND"?"Found person":data?"Missing person":"My report"}</h1>{problem}
 {data&&<><SearchResult r={data}/>
 <details className="card" open={data.report_type==="MISSING"&&data.photos.some((p:Row)=>p.state==="REJECTED")}>
 <summary>My submission</summary><ReportView report={data} owner/>
 {data.status!=="CLOSED"&&<button className="link" onClick={()=>api("/reports/"+id+"/retention-request",{}).then(r=>show(r.message)).catch(e=>show(e.message))}>Request withdrawal</button>}
 {msg&&<p role="status">{msg}</p>}</details></>}</main>
}
export function Intake({user,missing}:{user:Account,missing:boolean}){
 const count=5
 const [limits,setLimits]=useState({zone:"",earliest:"1900-01-01",offset:0,search:false})
 const [dateIssue,showDateIssue]=useState("")
 function clock(){return new Date(Date.now()+limits.offset)}
 useEffect(()=>{
  let active=true
  function sync(){api("/reports/date-limits").then(r=>{
   if(active&&Number.isFinite(Date.parse(r.now)))setLimits({zone:r.zone,earliest:r.earliest,search:r.photo_search===true,offset:Date.parse(r.now)-Date.now()})
  }).catch(()=>{/* The date validation endpoint checks the server clock again. */})}
  sync()
  const interval=setInterval(sync,60000)
  return ()=>{active=false;clearInterval(interval)}
 },[])
 function checkDate(input:HTMLInputElement,blur=false){
  input.max=dateMaximum(exact,clock(),limits.zone)
  const future=input.validity.rangeOverflow
  if(future){
   showDateIssue("The date and time cannot be in the future.")
   if(blur)input.value=""
  }else if(!blur||input.value)showDateIssue("")
 }
 const [phase,next]=useState(1),[time,precision]=useState("DATE_ONLY"),[manual,toggle]=useState(false)
 const exact=time==="EXACT"
 const [items,set]=useState<Item[]>([]),[error,fail]=useState(""),[receipt,done]=useState<Row>(),[busy,wait]=useState(false),[id]=useState(key)
 const checks=usePhotoSet(items)
 const needed=1
 const reason=manual?"":checks.pending?"Checking your photos together...":
  checks.blocked||items.some(p=>p.answer==="DIFFERENT"||p.error)?"Resolve the highlighted photo issues above.":
  items.length<needed?"Add "+(needed-items.length)+" more "+(needed-items.length===1?"photo":"photos")+" to continue.":
  !complete(items,missing)?"Wait for the photo checks to finish.":""
 async function submit(e:React.FormEvent<HTMLFormElement>){
  const values=form(e);fail("")
  wait(true)
  try{
   if(phase===1){
    await api("/reports/validate-date?kind="+(missing?"MISSING":"FOUND"),dateFields(values,clock(),limits.zone,limits.earliest))
    next(2);window.scrollTo(0,0);return
   }
   if(!missing&&manual&&!values.additional_details?.trim()){
    fail("Describe the circumstances for a details-only report.");next(1);window.scrollTo(0,0);return
   }
   if(reason)return
   const result=await api("/reports/"+(missing?"missing":"found"),finalize(values,items,manual,clock(),limits.zone,limits.earliest),"POST","",id)
   done(result);window.scrollTo(0,0)
  }catch(e:any){
   fail(e.temporary?(phase===1?"We could not check the date. Your details are still here. Please try again.":"We could not confirm submission. Check My reports before trying again. Your details are still here."):e.message)
   if(e.code==="INVALID_DATE"||e.code==="FUTURE_DATE"){next(1);window.scrollTo(0,0)}
   const pos=/Photo (\d+)/.exec(e.message)
   if(pos)set(old=>old.map((p,i)=>i+1===Number(pos[1])?{...p,state:"REJECTED",error:e.message}:p))
  }finally{wait(false)}
 }
 if(receipt)return <main id="main" className="wrap narrow desk"><div className="card stack">
 <h1>Report received</h1>
 <LiveReceipt id={receipt.report_id}/>
 <a href={"/"+user.role.toLowerCase()+"/reports/"+receipt.report_id}>View my report</a></div></main>
 return <main id="main" className="wrap desk intake">
 <Heading title={missing?"Report Missing Person":"Report Found Person"}><a href="/user">&larr; My reports</a></Heading>
 <form onSubmit={submit} className="board form-shell">
 <div className="steps">
 <span className={phase===1?"selected":"done"}><i>1</i>Details</span><hr/>
 <span className={phase===2?"selected":""}><i>2</i>Photos &amp; consent</span>
 </div>
 <div hidden={phase!==1}><div className="fields">
 <label>{missing?"Full name":"Name (if known)"}<input name="full_name" required={missing} maxLength={150}/></label>
 {missing&&<label>Your relationship<input name="relationship" required maxLength={100}/></label>}
 <label>Gender<select name="gender"><option value="UNKNOWN">Unknown</option><option value="MALE">Male</option><option value="FEMALE">Female</option></select></label>
 <label>Age (if known)<input type="number" name="age_at_event" min={0} max={125}/></label>
 <label>Under 18 at event?<select name="is_child"><option value="">Unknown</option><option value="yes">Yes</option><option value="no">No</option></select></label>
 <label>Date type<select name="event_time_precision" value={time} onChange={e=>{precision(e.target.value);showDateIssue("");fail("")}}><option value="DATE_ONLY">Date only</option><option value="APPROXIMATE">Approximate date</option><option value="EXACT">Date and time</option>{missing&&<option value="UNKNOWN">Unknown</option>}</select></label>
 {time!=="UNKNOWN"&&<label>{missing?"Missing":"Found"} date<input name="event_datetime" key={time==="EXACT"?"moment":"day"} type={time==="EXACT"?"datetime-local":"date"} required={phase===1}
  min={limits.earliest+(exact?"T00:00":"")} max={dateMaximum(exact,clock(),limits.zone)}
  aria-invalid={!!dateIssue} aria-describedby={dateIssue?"event-error":undefined}
  onFocus={e=>{e.currentTarget.max=dateMaximum(exact,clock(),limits.zone)}}
  onChange={e=>{fail("");checkDate(e.currentTarget)}} onBlur={e=>checkDate(e.currentTarget,true)}
  onInvalid={e=>{
   const v=e.currentTarget.validity
   if(!dateIssue)showDateIssue(v.rangeOverflow?"The date and time cannot be in the future.":v.rangeUnderflow?"Choose a date on or after "+limits.earliest+".":"Enter a valid date for this event.")
  }}/>{dateIssue&&<span className="error" id="event-error" role="alert">{dateIssue}</span>}</label>}
 <label>{missing?"Last known":"Found"} location<input name="event_location" required/></label>
 <label>Clothing<input name="clothing_description"/></label><label>Identifying marks<input name="distinguishing_marks"/></label>
 </div><label>{missing?"Additional details":"Circumstances (optional)"}<textarea name="additional_details" rows={2} maxLength={1500}/></label></div>
 <div hidden={phase!==2} className="photo-stage"><strong>Provide 1 to 5 distinct photos. One clear photo is enough.</strong>
 <div hidden={manual}><Photos items={items} set={set} checks={checks} max={count} confirm={missing}/></div>
 <div className="photo-consent">
 <label className="check"><input type="checkbox" checked={manual} onChange={e=>{toggle(e.target.checked);fail("")}}/>Send details only if photos are unsafe or unavailable.</label>
 {manual&&<p className="notice" role="status">Manual review only.</p>}
 <p className="contact-note">Contact · {user.email} · {user.phone_number}</p>
 {!manual&&limits.search&&<div className="search-consent">
  <label className="check"><input type="checkbox" name="matching_consent" required={phase===2}/>I authorize photo matching with current and future {missing?"found":"missing"} reports.</label>
  <small>Local demo only. Use authorized test photos. Embeddings are stored privately, never used for training.</small>
 </div>}
 {!manual&&!limits.search&&<p className="notice">Automatic search unavailable. Manual review only.</p>}
 <label className="check"><input type="checkbox" name="consent" required={phase===2}/>My contact details are correct. I can share this report and its photos privately.</label></div>
 {reason&&<p className="photo-reason" role="status">{reason}</p>}</div>
 <Feedback error={error}/><div className="form-end line">
 <small>{missing?"In danger? Call emergency services.":<>Child alone? <a href="tel:15">Call police (15 in Pakistan)</a> now.</>}</small>{phase===2&&<button type="button" className="link" onClick={()=>next(1)}>Back</button>}
 <Button disabled={busy||phase===2&&!!reason}>{busy?(phase===1?"Checking date...":"Submitting..."):phase===1?"Continue":"Submit report"}<ArrowRight size={18}/></Button></div></form></main>
}
