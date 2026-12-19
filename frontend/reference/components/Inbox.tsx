import {useState} from "react"
import {Bell,Check,CheckCheck,ShieldCheck,ArrowUpRight} from "lucide-react"
import {api,Row} from "../services/api"
import {refreshViews} from "../services/live"
import {date,time,Empty,Segments,Pages,useRecords} from "./DeskUI"

export function Inbox({compact=false}:{compact?:boolean}){
 const {all,more,loading,error,load,busy}=useRecords("/notifications/me")
 const [view,set]=useState("all"),[page,go]=useState(0),[working,wait]=useState(false),[problem,fail]=useState("")
 const staff=location.pathname.startsWith("/authority")
 const unread=all.filter(n=>!n.is_read)
 const rows=view==="all"?all:view==="unread"?unread:all.filter(n=>n.is_read)
 const current=Math.min(page,Math.max(0,Math.ceil(rows.length/10)-1))
 async function mark(items:Row[]){
  fail("");wait(true)
  try{for(const n of items)await api("/notifications/"+n.notification_id+"/read",{},"PATCH")}
  catch(e:any){fail(e.message)}
  finally{wait(false);refreshViews()}
 }
 const Title=compact?"h2":"h1"
 return <section className="board inbox">
 <div className="inbox-title"><Title>Notifications</Title>{!!unread.length&&<span className="count">{unread.length} unread</span>}
 {compact?<a href="/user/notifications">View all</a>:unread.length>0&&<button className="link" disabled={working} onClick={()=>mark(unread)}><CheckCheck size={16}/>{more?"Mark loaded as read":"Mark all as read"}</button>}</div>
 {!compact&&<div className="toolbar"><Segments labels={{all:"All",unread:"Unread",read:"Read"}} value={view} set={v=>{set(v);go(0)}}/>
 {more&&<button className="link" disabled={busy} onClick={()=>load(true)}>{busy?"Loading…":"Load older notifications"}</button>}</div>}
 {(error||problem)&&<p role="alert" className="error">{problem||error}</p>}
 {loading?<p className="muted">Loading…</p>:!rows.length&&<Empty>No {view==="all"?"":view+" "}notifications</Empty>}
 {rows.slice(compact?0:current*10,compact?3:(current+1)*10).map(n=>{
  const href=staff&&n.case_id?"/authority/cases/"+n.case_id:(!staff&&n.report_id&&/^\/(user|finder|reporter)/.test(location.pathname))?"/user/reports/"+n.report_id:""
  const Icon=n.title.includes("match")?ShieldCheck:Bell
  const body=<><strong>{n.title}{href&&<ArrowUpRight size={13}/>}</strong>
  {!compact&&<small>{n.title==="Similar photo found"?"Please wait for a callback.":n.message}</small>}
  <time>{date(n.created_at)} · {time(n.created_at)}</time></>
  return <article className={"notice-row"+(n.is_read?"":" fresh")} key={n.notification_id}>
  <span className="stamp"><Icon size={17}/></span>
  {href?<a className="notice-text" href={href}>{body}</a>:<div className="notice-text">{body}</div>}
  {!n.is_read&&<button className="link" disabled={working} title="Mark as read" aria-label="Mark as read" onClick={()=>mark([n])}><Check size={16}/>{!compact&&<span>Mark read</span>}</button>}</article>
 })}
 {!compact&&(rows.length>10||more)&&<Pages page={current} set={n=>{if(n*10>=rows.length&&more)load();go(n)}} count={rows.length} more={more}/>}
 </section>
}
