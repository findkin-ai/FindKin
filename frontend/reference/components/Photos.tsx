import {Modal} from "./DeskUI"
import {refreshViews} from "../services/live"
import {useEffect,useRef,useState} from "react"
import {ArrowUp,ArrowDown,UploadCloud} from "lucide-react"
import {api,base,key,Row,submitPhoto} from "../services/api"
import {accepted,complete,move,subjectChecks} from "../lib/photos.mjs"
import {FoundFollowup,knownDetails} from "./FoundFollowup"
import PhotoGuide from "./PhotoGuide"
import {usePhotoSet} from "./usePhotoSet"
import {Button} from "./ui/button"

export type Item={id:string,file:File,url:string,state:string,progress:number,error?:string,token?:string,answer?:string}
export function Photos({items,set,max,checks,confirm=false}:{checks:ReturnType<typeof usePhotoSet>,confirm?:boolean,items:Item[],set:React.Dispatch<React.SetStateAction<Item[]>>,max:number}){
 const urls=useRef(new Set<string>()),queue=useRef(Promise.resolve())
 const [warning,warn]=useState("")
 useEffect(()=>()=>urls.current.forEach(url=>URL.revokeObjectURL(url)),[])
 function process(item:Item){
  const change=(values:Partial<Item>)=>set(old=>old.map(p=>p.id===item.id?{...p,...values}:p))
  change({state:"UPLOADING",progress:0,error:"",answer:"",token:undefined})
  queue.current=queue.current.then(async()=>{
   try{
    const r=await submitPhoto(item.file,n=>change({progress:n,state:n===100?"VALIDATING":"UPLOADING"}))
    if(r.upload_id&&r.status==="QUALITY_CHECKED")change({state:r.status,token:r.upload_id,progress:100,answer:confirm?"UNSURE":undefined})
    else change({state:r.code==="PROCESSING_UNAVAILABLE"?r.code:"REJECTED",error:r.message})
   }catch{change({state:"PROCESSING_UNAVAILABLE",error:"Upload unavailable. Your details remain in this open form. Retry when ready."})}
  })
 }
 function add(files:FileList|null,replace?:Item){
  if(!files?.length)return
  const list=Array.from(files)
  if(items.length+list.length-(replace?1:0)>max){warn("Choose up to "+max+" photos for this step.");return}
  warn("")
  for(const file of list){
   if(replace){URL.revokeObjectURL(replace.url);urls.current.delete(replace.url)}
   const url=URL.createObjectURL(file); urls.current.add(url)
   const item={id:key(),url,file,state:"UPLOADING",progress:0}
   set(old=>replace?old.map(i=>i.id===replace.id?item:i):[...old,item])
   process(item)
  }
 }
 return <div className="upload-zone">
 {confirm&&max>1&&<details><summary>Photo tips</summary><PhotoGuide/></details>}
 <p>One face per photo. JPG, PNG or WebP, up to 20 MB.</p>
 <label className="upload"><UploadCloud/> Choose photos<input aria-label="Choose photos" type="file" accept="image/png,image/jpeg,image/webp" multiple={max>1} onChange={e=>{add(e.target.files);e.target.value=""}}/></label>
 <p aria-live="polite">{checks.pending?"Checking photos together...":(accepted(items).length-Object.keys(checks.issues).length)+" passed quality checks"} · maximum {max}</p>
 {checks.error&&<div role="alert" className="error">{checks.error} <button type="button" className="link" onClick={checks.retry}>Retry check</button></div>}
 {Object.keys(checks.issues).length>0&&<p className="error" role="alert">Replace or remove the highlighted photos. Your other photos and details are saved in this form.</p>}
 {confirm&&!checks.blocked&&items.some(p=>p.answer==="UNSURE")&&<p className="notice" role="status">Use only photos of the same person.</p>}
 {(warning||items.some(i=>i.error))&&<p role="alert" className="error">{warning||"Check the highlighted photos below. Your other photos remain in this form."}</p>}
 <div className="photo-grid">{items.map((p,i)=><div className="photo" key={p.id} data-issue={!!(p.error||p.answer==="DIFFERENT"||checks.issues[p.token||""])}>
 <img src={p.url} alt={"Photo "+(i+1)+" preview"}/><div className="photo-content"><b>{i+1}. {checks.issues[p.token||""]||p.answer==="DIFFERENT"?"Needs correction":p.state==="QUALITY_CHECKED"?"Quality checked":p.state.replaceAll("_"," ")}</b>
 {checks.issues[p.token||""]&&<p role="alert" className="error">{checks.issues[p.token||""]}</p>}
 {confirm&&p.state==="QUALITY_CHECKED"&&!checks.issues[p.token||""]&&<>
 <label><span>Same person?</span>
 <select aria-label={"Person in photo "+(i+1)} value={p.answer||""} onChange={e=>{
   const answer=e.target.value
   set(old=>old.map(t=>t.id===p.id?{...t,answer}:t))
 }}>
 <option value="SAME">Yes, same person</option>
 <option value="DIFFERENT">No, different person</option><option value="UNSURE">Unsure</option>
 </select></label>
 {p.answer==="DIFFERENT"&&<p className="error" role="alert">Photo {i+1} was marked as a different person. Replace or remove it to continue.</p>}
 </>}
 {p.state==="UPLOADING"&&<progress max={100} value={p.progress}/>}
 {p.error&&<p className="error">{p.error}</p>}
 <div className="row">
 <label className="link replace">Replace Photo<input aria-label={"Replace Photo "+(i+1)} type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>{add(e.target.files,p);e.target.value=""}}/></label>
 {p.error&&<button className="link" type="button" onClick={()=>process(p)}>Retry</button>}
 <button className="link" type="button" onClick={()=>{URL.revokeObjectURL(p.url);urls.current.delete(p.url);set(old=>old.filter(t=>t.id!==p.id))}}>Remove</button>
 {i>0&&<button type="button" className="link" aria-label="Move up" onClick={()=>set(move(items,i,-1))}><ArrowUp size={16}/></button>}
 {i+1<items.length&&<button type="button" className="link" aria-label="Move down" onClick={()=>set(move(items,i,1))}><ArrowDown size={16}/></button>}
 </div></div></div>)}</div>
 </div>
}

function PrivateImage({id,purpose,alt,thumb=false}:{id:string,purpose:string,alt:string,thumb?:boolean}){
 const [url,set]=useState(""),[error,fail]=useState(false)
 useEffect(()=>{
  const c=new AbortController()
  let src=""
  fetch(base+"/media/"+id+(thumb?"?thumb=true":""),{credentials:"include",cache:"no-store",signal:c.signal,
   headers:purpose?{"X-Purpose":purpose}:{}}).then(r=>{if(!r.ok)throw Error();return r.blob()})
  .then(blob=>{if(!c.signal.aborted){src=URL.createObjectURL(blob);set(src)}})
  .catch(()=>{if(!c.signal.aborted)fail(true)})
  return ()=>{c.abort();if(src)URL.revokeObjectURL(src)}
 },[id,purpose,thumb])
 return error?<small role="alert">Photo unavailable</small>:url?<img src={url} alt={alt}/>:<small>Loading...</small>
}
export function Evidence({report,purpose=""}:{report:Row,purpose?:string}){
 const [selected,show]=useState("")
 const items:Row[]=report.photos,index=items.findIndex(p=>p.image_id===selected)
 return <div className="private-grid">
 {items.map((p,i)=><button type="button" key={p.image_id+purpose} onClick={()=>show(p.image_id)}>
 <PrivateImage thumb id={p.image_id} purpose={purpose} alt={"Photo "+(i+1)}/>
 <small>{i+1}{p.state==="REJECTED"?" - Replace":p.unsure?" - Unsure":""}</small></button>)}
 {index>=0&&<Modal title={"Photo "+(index+1)+" of "+items.length} wide close={()=>show("")}>
  <div className="evidence-large"><PrivateImage key={selected+purpose} id={selected} purpose={purpose} alt="Selected private evidence"/></div>
  {items.length>1&&<div className="line between"><button className="link" onClick={()=>show(items[(index+items.length-1)%items.length].image_id)}>Previous</button>
   <button className="link" onClick={()=>show(items[(index+1)%items.length].image_id)}>Next</button></div>}
 </Modal>}
 </div>
}
export function Supplement({report,staff=false}:{report:Row,staff?:boolean}){
 const [items,set]=useState<Item[]>([]),[error,fail]=useState("")
 const checks=usePhotoSet(items,staff?undefined:report.report_id)
 const rejected=report.photos.find((p:Row)=>p.state==="REJECTED")
 const automatic=!staff&&!rejected&&report.report_type==="FOUND"&&report.update?.status==="COMPLETE_PHOTOS"
 const voluntary=!staff&&!rejected&&report.report_type==="FOUND"&&report.update?.optional_photos===true
 const requested=voluntary||automatic||(!staff&&report.report_type==="FOUND"&&!rejected&&report.update?.status==="MORE_PHOTOS")
 const [saving,save]=useState(false)
 function reopen(){
  if(!staff&&location.pathname.endsWith("/new"))location.replace("/finder/reports/"+report.report_id)
  else {set([]);save(false);refreshViews()}
 }
 async function skip(){
  save(true);fail("")
  try{await api("/reports/"+report.report_id+"/continue-review",{});reopen()}
  catch(e:any){fail(e.message);save(false)}
 }
 const limit=rejected?1:requested?report.update.maximum:(report.photo_limit??5)-report.photos.length
 const minimum=requested?report.update.minimum:1
 if(limit<1||(!staff&&!rejected&&!requested&&!report.can_add_photos))return null
 const content=<form onSubmit={async e=>{
  e.preventDefault()
  if(saving||checks.blocked||!complete(items,!staff))return
  save(true);fail("")
  const data=new FormData(e.currentTarget)
  const fields=Object.fromEntries(data)
  try{await api("/reports/"+report.report_id+"/evidence",{consent:true,photos:accepted(items),photo_checks:subjectChecks(items),replace_image_id:rejected?.image_id,
   voluntary:voluntary||undefined,found_info:requested?knownDetails(data):undefined,
   details:staff&&report.report_type==="FOUND"?{gender:report.gender,event_time_precision:report.event_time_precision,full_name:fields.full_name||null,age_at_event:fields.age_at_event?Number(fields.age_at_event):null,clothing_description:fields.clothing_description||null,distinguishing_marks:fields.distinguishing_marks||null}:undefined})
   reopen()}catch(e:any){fail(e.message);save(false)}
 }}>
 {rejected&&<p>Replace only the marked photo.</p>}
 {staff&&report.report_type==="FOUND"&&<><label>Subject name if known<input name="full_name"/></label><label>Estimated age<input type="number" name="age_at_event"/></label><label>Clothing<input name="clothing_description"/></label><label>Marks<input name="distinguishing_marks"/></label></>}
 {requested&&<FoundFollowup report={report}/>}
 <Photos items={items} set={set} checks={checks} max={limit} confirm={!staff}/>
 {!automatic&&!voluntary&&<p>Choose {minimum===limit?limit:minimum+" to "+limit} {limit===1?"photo":"photos"}.</p>}
 <label className="check"><input required type="checkbox"/> I am authorized to share these photos.</label>
 {error&&<p role="alert" className="error">{error}</p>}
 <div className="row"><Button disabled={saving||checks.blocked||items.length<minimum||items.length>limit||!complete(items,!staff)}>Save photos</Button>
 {automatic&&<button type="button" className="link" disabled={saving} onClick={skip}>Keep one photo</button>}</div></form>
 if(automatic||voluntary){
  const label="Add up to "+limit+" more photos"
  const intro=<p>First photo saved. Use existing photos only.</p>
  if(automatic||report.update.status==="NO_CONFIRMED_MATCH")return <section className="stack finder-add">
   <h2>{label} (optional)</h2>{intro}{content}
  </section>
  return <details className="finder-add">
   <summary>{label} for private review (optional)</summary>
   {intro}{content}
  </details>
 }
 return <details><summary>{rejected?"Replace affected photo":requested?"Provide requested photos":"Authorized follow-up"}</summary>{content}</details>
}
