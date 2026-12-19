import {useEffect,useRef,useState,ReactNode} from "react"
import {ChevronLeft,ChevronRight,Inbox,X,Search} from "lucide-react"
import {api,Row} from "../services/api"
import {useLiveData} from "../services/live"

export type Act=(path:string,data:Row,method?:string)=>Promise<boolean>
export const fmt=(value:unknown)=>String(value??"—").toLowerCase().replaceAll("_"," ").replace(/^./,c=>c.toUpperCase())
export const date=(value:string)=>new Date(value).toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"numeric"})
export const time=(value:string,seconds=false)=>new Date(value).toLocaleTimeString("en-GB",{hour:"2-digit",minute:"2-digit",second:seconds?"2-digit":undefined})
export const amount=(v:number)=>Number(v).toLocaleString("en-US")
export function Pill({value,kind}:{value:string,kind?:string}){
 const tone=kind??(/^(ok|active|approved|completed|online|verified|validated|reunited|success)$/i.test(value)?"good":
 /failed|rejected|suspended|offline|error|withdrawn|unavailable/i.test(value)?"bad":
 /pending|priority|review|requested|processing|queued/i.test(value)?"wait":"quiet")
 return <span className={"pill "+tone}>{fmt(value)}</span>
}
export function Heading({title,children}:{title:string,children?:ReactNode}){
 return <div className="desk-heading"><h1>{title}</h1><div className="line">{children}</div></div>
}
export function Avatar({name}:{name:string}){
 const words=name.trim().split(/\s+/)
 return <span aria-hidden="true" className={"initials tint"+(name.charCodeAt(0)%4)}>{words.slice(0,2).map(w=>w[0]).join("").toUpperCase()}</span>
}
export function Facts({data}:{data:Row}){
 return <dl className="facts">{Object.entries(data).filter(([,v])=>v!=null&&v!=="").map(([field,value])=>
 <div key={field}><dt>{fmt(field)}</dt><dd>{typeof value==="boolean"?value?"Yes":"No":Array.isArray(value)?value.join(", "):typeof value==="object"?<Facts data={value}/>:String(value)}</dd></div>)}</dl>
}
export function Modal({title,close,children,wide=false}:{title:string,close:()=>void,children:ReactNode,wide?:boolean}){
 const ref=useRef<HTMLDialogElement>(null)
 useEffect(()=>{const el=ref.current!;el.showModal();return ()=>el.close()},[])
 return <dialog ref={ref} className={"desk-modal"+(wide?" wide":"")} aria-label={title}
  onCancel={e=>{e.preventDefault();close()}} onClick={e=>{if(e.target===ref.current)close()}}>
  <div><div className="modal-title"><h2>{title}</h2><button className="tool-icon" aria-label="Close" onClick={close}><X size={18}/></button></div>{children}</div>
 </dialog>
}
export function Segments({labels,value,set}:{labels:Record<string,string>,value:string,set:(v:string)=>void}){
 return <div className="segments">{Object.entries(labels).map(([v,t])=><button type="button" key={v} aria-pressed={v===value} onClick={()=>set(v)}>{t}</button>)}</div>
}
export function Empty({children}:{children:ReactNode}){
 return <div className="desk-empty"><Inbox size={23}/>{children}</div>
}
export function SearchBox({value,set,placeholder}:{value:string,set:(v:string)=>void,placeholder:string}){
 return <label className="desk-search"><Search size={16}/><input type="search" placeholder={placeholder} aria-label={placeholder} value={value} onChange={e=>set(e.target.value)}/></label>
}
export function Pages({page,set,count,size=10,more=false}:{page:number,set:(v:number)=>void,count:number,size?:number,more?:boolean}){
 const start=page*size, end=Math.min(start+size,count)
 return <div className="page-foot"><small>{count?(start+1)+"–"+end+(more?"":" of "+amount(count)):"0 records"}</small>
 <div className="line"><button type="button" className="tool-icon" aria-label="Previous page" disabled={!page} onClick={()=>set(page-1)}><ChevronLeft size={16}/></button>
 <b>{page+1}</b><button type="button" className="tool-icon" aria-label="Next page" disabled={!more&&end>=count} onClick={()=>set(page+1)}><ChevronRight size={16}/></button></div></div>
}
// Lists arrive 25 at a time. Scan additional pages on demand. Keep private data in memory only.
export function useRecords(path:string,rev=0){
 const [tail,save]=useState<Row[][]>([]),[busy,wait]=useState(false),[error,fail]=useState("")
 const {data,error:firstError}=useLiveData<Row[]>(path+(path.includes("?")?"&":"?")+"page=0","",rev)
 const first=data||[]
 const key=JSON.stringify(first)
 const run=useRef(0)
 useEffect(()=>{run.current++;save([]);wait(false);fail("");return ()=>{run.current++}},[path,key,rev])
 const all=[...first,...tail.flat()]
 const more=(tail.at(-1)??first).length===25
 async function load(rest=false){
  if(!more||busy)return
  const token=++run.current
  wait(true);fail("")
  try{
   let index=tail.length+1
   do{
    const chunk=await api<Row[]>(path+(path.includes("?")?"&":"?")+"page="+index++)
    if(token!==run.current)return
    save(t=>[...t,chunk])
    if(chunk.length<25)break
   }while(rest)
  }catch(e:any){if(run.current===token)fail(e.message)}
  finally{if(run.current===token)wait(false)}
 }
 return {all,more,busy,load,loading:!data&&!firstError,error:error||firstError}
}
