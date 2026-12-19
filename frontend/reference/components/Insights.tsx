import {useState,useEffect} from "react"
import {Activity,ArrowUpRight,BarChart3,ChevronDown,ArrowRight,Plus,Download,ListFilter,CheckCircle2,AlertCircle,Boxes,Database,FileText,FolderOpen,HardDrive,Image,Layers,ScanFace,ShieldCheck,Users,Server,Cpu,ChartPie,CalendarDays,Landmark} from "lucide-react"
import type {LucideIcon} from "lucide-react"
import {Row} from "../services/api"
import {useLiveData,logout} from "../services/live"
import {amount,date,Empty,Facts,fmt,Heading,Pill,SearchBox,Modal,Segments,useRecords} from "./DeskUI"

const total=(r:Row)=>Object.values(r).reduce((a:number,b)=>a+Number(b),0)
export function bytes(value:number){
 if(!value)return "0 B"
 const units=["B","KB","MB","GB","TB"],i=Math.min(4,Math.floor(Math.log10(value)/3))
 return Number((value/1000**i).toFixed(2))+" "+units[i]
}
function Tiles({cells}:{cells:[LucideIcon,string,string,string?][]}){
 return <div className="tiles">{cells.map(([Icon,label,value,href],i)=>{
 const inner=<><span className={"stamp tint"+i}><Icon size={19}/></span><div><small>{label}</small><strong>{value}</strong></div></>
 return href?<a key={label} href={href} className="tile">{inner}<ArrowUpRight size={15}/></a>:<div key={label} className="tile">{inner}</div>
 })}</div>
}
function Health({data:d}:{data:Row}){
 const checks:[LucideIcon,string,boolean,string?][]=[
 [Database,"Database",d.database],[HardDrive,"Storage",d.storage],[ScanFace,"Detector",d.detector],[Cpu,"Worker",d.worker],
 [Layers,"Vector storage",d.vector_storage==="pgvector",d.vector_storage],[ShieldCheck,"Checkpoint",d.checkpoint==="VALIDATED",fmt(d.checkpoint)]]
 return <>
 <div className="board-head"><h2>Core services</h2>{checks.every(c=>c[2])?<Pill value="Online"/>:<Pill value="Check services" kind="wait"/>}</div>
 <div className="service-grid">{checks.map(([Icon,label,ok,state])=>
  <div key={label}><Icon size={18}/><div><strong>{label}</strong><small>{state??(ok?"Online":"Offline")}</small></div>
   {ok?<CheckCircle2 className="teal" size={16}/>:<AlertCircle className="amber" size={16}/>}</div>)}</div>
 <h3 className="subhead">Configuration</h3>
 <Facts data={{environment:fmt(d.environment),contact_delivery:fmt(d.contact_delivery),review_mode:fmt(d.review_mode),upload_limit:bytes(d.upload_limit),model:d.model}}/>
 </>
}
function Storage({data:d}:{data:Row}){
 return <><Tiles cells={[[Image,"Photos",amount(d.photos)],[HardDrive,"Original storage",bytes(d.original_bytes)],[Boxes,"Verification storage",bytes(d.verification_bytes)]]}/>
 <div className="duo">
  <section className="board"><h2>Cleanup</h2><Facts data={{pending_cleanups:d.cleanup_pending,account_cleanups:d.account_cleanups_pending}}/></section>
  <section className="board"><h2>Retention</h2><Facts data={{retention_days:d.retention_days,source_days:d.source_days}}/></section>
 </div></>
}
function Distribution({data:d}:{data:Row}){
 const count=total(d.reports)
 const missing=d.reports.MISSING??0
 return <div className="volume">
 <div className="donut" style={{background:count?"conic-gradient(var(--accent) "+missing*100/count+"%,var(--sky) 0)":"var(--line)"}}>
  <div><strong>{amount(count)}</strong><small>Reports</small></div>
 </div>
 <div className="legend">{["MISSING","FOUND"].map(k=><div key={k}><i/>{fmt(k)}<strong>{amount(d.reports[k]||0)}</strong></div>)}</div>
 <div className="mini-bars">{Object.entries<number>(d.processing).map(([key,value])=>
  <div key={key}><span>{fmt(key)}</span><b>{value}</b><progress value={value} max={count||1}/></div>)}
 {!count&&<small>No reports yet</small>}</div>
 </div>
}
function Panel({panel,data}:{panel:string,data:Row}){
 const {data:stats,error}=useLiveData(["metrics","health"].includes(panel)?"/admin/"+panel:"")
 if(panel==="volume")return <Distribution data={data}/>
 if(panel==="totals")return <div className="breakdown">{["accounts","cases","reports","processing","decisions","reviews"].map(field=>
  <section key={field}><h3>{fmt(field)} <span>{amount(total(data[field]))}</span></h3>
  {Object.keys(data[field]).length>0?<Facts data={data[field]}/>:<small>No records</small>}</section>)}</div>
 if(error)return <p className="error">{error}</p>
 if(!stats)return <p>Loading…</p>
 if(panel==="health")return <Health data={stats}/>
 return <table className="records"><thead><tr><th>Service</th><th>Samples</th><th>95th percentile</th><th>Failures</th></tr></thead>
 <tbody>{["api","worker"].map(k=><tr key={k}><td>{k==="api"?"API":"Worker"}</td><td>{stats[k].samples}</td><td>{stats[k].p95_ms==null?"—":stats[k].p95_ms+" ms"}</td><td>{stats[k].failures}</td></tr>)}</tbody></table>
}
// Decorative case markers. Never use a subject's photograph in a list.
function CaseIcon({id}:{id:string}){
 const key=id.replaceAll("-","")
 const n=(parseInt(key.slice(-5),16)||0)%6
 const [edge,paper,shirt]=[
  ["#719ead","#e5f1f3","#69b9ac"],["#d9a060","#fff0da","#e8a75f"],["#7f95bc","#e5edfa","#82a2d2"],
  ["#71a398","#e2f3e8","#8abf91"],["#a491c2","#f1e9fa","#ad91cd"],["#da955f","#fff1dd","#df7b65"]
 ][n]
 const long=n%2===1,skin=n%3?"#ffdbb9":"#ebbf9f"
 return <svg className="case-icon" viewBox="0 0 64 64" aria-hidden="true">
  <circle cx="32" cy="32" r="30.5" fill="#fff" stroke={edge} strokeWidth="1.4"/>
  <circle cx="32" cy="32" r="27.5" fill={paper}/>
  <g stroke="#5b423a" strokeWidth="1" strokeLinecap="round" strokeLinejoin="round">
   {long&&<path d="M16 26Q18 11 32 12T48 28L52 43Q49 49 41 47H21Q15 53 11 44Z" fill="#56382e"/>}
   <path d="M15 52Q17 45 28 43H36Q48 45 49 52Q32 66 15 52Z" fill={shirt}/>
   <path d="M28 39V44Q32 50 36 44V39" fill={skin}/>
   <path d="M25 45Q32 55 39 45" fill="none"/>
   <path d="M19 28C12 25 14 36 20 35Q22 43 32 43T45 35C51 36 52 25 45 28L44 20H20Z" fill={skin}/>
   <path d={long?"M18 29C12 8 49 4 46 29Q40 26 39 20Q34 26 25 27L30 23Z":"M18 29Q13 23 18 19Q17 13 26 14Q32 8 39 13Q47 12 46 20Q50 24 45 29L41 22Q37 26 32 24L35 21Q28 26 22 22Z"} fill="#50352b"/>
   <path d="M23 28Q25 26 28 27M36 27Q39 26 41 28M29 37Q32 40 35 37" fill="none"/>
   <path d="M25 31V32M39 31V32" strokeWidth="2.5"/>
  </g>
  <path d="M21 35h3M40 35h3" stroke="#ed9483" opacity=".75" strokeWidth="2" strokeLinecap="round"/>
 </svg>
}
function startSummaryDownload(d:Row){
 const rows=[["Category","Status","Count"],["Authorities","Approved",d.approved_authorities],["Reports","Priority",d.priority_reports]]
 for(const field of ["cases","reports","accounts","processing","decisions","reviews"]){
  for(const [state,count] of Object.entries(d[field])){
   rows.push([fmt(field),fmt(state).replace(/[^a-z0-9 ]/gi,""),Number(count)])
  }
 }
 const link=document.createElement("a")
 const url=URL.createObjectURL(new Blob([rows.map(r=>r.join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"}))
 link.href=url
 link.download="FindKin-summary-"+new Date().toISOString().slice(0,10)+".csv"
 link.click()
 setTimeout(()=>URL.revokeObjectURL(url),1000)
}
function ReportPicker({close}:{close:()=>void}){
 const [choice,choose]=useState("reporter"),[problem,fail]=useState(""),[busy,wait]=useState(false)
 return <Modal title="New Report" close={close}>
 <p>Reports are filed from a User account. Choose a form to continue.</p>
 <Segments labels={{reporter:"Missing person",finder:"Found person"}} value={choice} set={choose}/>
 {problem&&<p className="error" role="alert">{problem}</p>}
 <button className="button" disabled={busy} onClick={async()=>{
   wait(true)
   try{await logout(choice==="finder"?"/login/user?role=finder":"/login/user?role=reporter")}catch{wait(false);fail("Could not sign out. Try again.")}
 }}>Sign out and continue as User <ArrowRight size={16}/></button>
 <button type="button" className="link" onClick={close}>Cancel</button>
 </Modal>
}
function RecentCases(){
 const [q,search]=useState(""),[status,filter]=useState(""),[type,kind]=useState(""),[filters,show]=useState(false)
 const {all,more,load,busy,loading,error}=useRecords("/admin/cases")
 const needle=q.toLowerCase().trim().replace(/^case\s*/,"").replace(/^#/,"")
 const rows=all.filter(c=>(!status||c.status===status)&&(!type||c.types.includes(type))&&
  [c.case_id,c.status,...c.types,...c.team,...c.processing,date(c.opened_at)].join(" ").toLowerCase().replaceAll("_"," ").includes(needle))
 const active=!!(needle||status||type)
 const scanning=active&&more&&rows.length<6&&!error
 useEffect(()=>{
  if(!scanning||busy)return
  const timer=setTimeout(()=>load(),300)
  return ()=>clearTimeout(timer)
 },[scanning,q,type,status,busy,all.length])
 const visible=rows.slice(0,6)
 return <section className="board recents">
 <div className="board-head">
  <h2>Recent Cases <small>({visible.length} {visible.length===1?"Case":"Cases"})</small></h2>
  <SearchBox value={q} set={search} placeholder="Search cases…"/>
  <button className="button small outline" aria-expanded={filters} onClick={()=>show(!filters)}><ListFilter size={16}/>Filters{(status||type)&&" •"}</button>
  <a href="/admin/cases">View All <ArrowRight size={16}/></a>
 </div>
 {filters&&<div className="case-filter line">
  <select aria-label="Report type" value={type} onChange={e=>kind(e.target.value)}><option value="">Both report types</option><option value="MISSING">Missing</option><option value="FOUND">Found</option></select>
  <select aria-label="Case status" value={status} onChange={e=>filter(e.target.value)}><option value="">All statuses</option>
   {Array.from(new Set(all.map(c=>c.status))).map(s=><option key={s} value={s}>{fmt(s)}</option>)}</select>
  <button className="link" onClick={()=>{search("");filter("");kind("")}}>Clear</button>
 </div>}
 {error?<p className="error">{error}</p>:loading?<p className="pad">Loading cases…</p>:!rows.length?<Empty>{scanning?"Searching…":active?"No matching cases":"No cases yet"}</Empty>:
 <div className="case-cards">{visible.map(c=>{
  const type=c.types.map(fmt).join(" + ")||"Merged"
  const subject=c.types.length===1?type+" person":type
  const handler=c.team.length?c.team.join(", "):c.processing.length?"Processing · "+c.processing.map(fmt).join(", "):"Unassigned"
  return <a key={c.case_id} className="recent" href={"/admin/cases/"+c.case_id}>
   <CaseIcon id={c.case_id}/>
   <div><strong>Case #{c.case_id.slice(0,8)} — {subject}</strong>
    <span>{handler}</span>
    <time dateTime={c.opened_at}>Reported {date(c.opened_at)}</time></div>
   <Pill value={c.priority?"Priority":c.status}/>
  </a>
 })}</div>}
 </section>
}
function Overview({data:d}:{data:Row}){
 const [panel,set]=useState(""),[create,pick]=useState(false)
 const metrics:[string,string,LucideIcon][]=[["volume","Report volume",ChartPie],["totals","System totals",BarChart3],["health","Service health",Activity],["metrics","Measurements",Server]]
 const today=new Date().toLocaleDateString("en-GB",{weekday:"long",day:"numeric",month:"short",year:"numeric"})
 return <>
 <div className="overview-head">
  <div><h1>Overview</h1><span>{today}</span></div>
  <div className="line">
   <button className="button small" onClick={()=>pick(true)}><Plus size={17}/>New Report</button>
   <button className="button small outline" title="Download summary counts as CSV" onClick={()=>startSummaryDownload(d)}><Download size={16}/>Export Data</button>
  </div>
 </div>
 {(d.approved_authorities===0||d.priority_reports>0)&&<div className="line">
  {d.approved_authorities===0&&<a className="attention" href="/admin/authorities">No approved officer · Add Authority <ArrowUpRight size={15}/></a>}
  {d.priority_reports>0&&<a className="attention" href="/admin/cases">{d.priority_reports} priority reports <ArrowUpRight size={15}/></a>}</div>}
 {create&&<ReportPicker close={()=>pick(false)}/>}
 {!panel&&<RecentCases/>}
 <div className="board explore"><div className="explore-bar">{metrics.map(([key,label,Icon])=><button type="button" key={key} aria-expanded={panel===key} onClick={()=>set(panel===key?"":key)}>
 <Icon size={16}/>{label}<ChevronDown size={14}/></button>)}</div>
 {panel&&<div className="explore-body" key={panel}>
 {panel==="totals"&&<Tiles cells={[[FolderOpen,"Cases",amount(total(d.cases)),"/admin/cases"],[FileText,"Reports",amount(total(d.reports)),"/admin/reports"],[Users,"Accounts",amount(total(d.accounts)),"/admin/users"],[Landmark,"Approved authorities",amount(d.approved_authorities),"/admin/authorities"]]}/>}
 <Panel panel={panel} data={d}/>
 <button className="link" onClick={()=>set("")}>Back to recent cases</button>
 </div>}</div>
 </>
}
export function Insights({section}:{section:string}){
 const {data,error}=useLiveData("/admin/"+section)
 if(error)return <p className="error" role="alert">{error}</p>
 if(!data)return <p>Loading…</p>
 if(section==="overview")return <Overview data={data}/>
 return <><Heading title={section==="health"?"System health":"Storage"}/>
 {section==="health"?<section className="board"><Health data={data}/></section>:<Storage data={data}/>}</>
}
