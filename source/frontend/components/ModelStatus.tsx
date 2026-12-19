import {useState} from "react"
import {AlertTriangle,BrainCircuit,CheckCircle2,Circle,Ellipsis,Settings2} from "lucide-react"
import {api,Row} from "../services/api"
import {refreshViews,useLiveData} from "../services/live"
import {Empty,Heading,Facts,Pill,Modal,fmt,amount} from "./DeskUI"

function millions(n:number){return n>=1e6?(n/1e6).toFixed(2)+"M":n?amount(n):"—"}
export default function ModelStatus(){
 const {data:d,error}=useLiveData("/admin/model-status")
 const registry=useLiveData<Row[]>("/admin/models")
 const health=useLiveData("/admin/health")
 const release=useLiveData<{enabled:boolean,available:boolean,active:boolean,message:string}>("/admin/model-release")
 const [busy,setBusy]=useState(false),[message,announce]=useState(""),[problem,fail]=useState("")
 const [selected,pick]=useState<Row>()
 async function changeMatching(enabled:boolean){
  setBusy(true);fail("");announce("")
  try{const response=await api("/admin/model-release",{enabled});announce(response.message);refreshViews()}
  catch(e:any){fail(e.message)}finally{setBusy(false)}
 }
 if(error)return <p role="alert" className="error">{error}</p>
 if(!d)return <p>Checking model…</p>
 return <><Heading title="Models">{health.data&&<Pill value={health.data.worker?"Worker online":"Worker offline"} kind={health.data.worker?"good":"bad"}/>}</Heading>
 <section className="board model">
  <div className="board-head"><span className="stamp"><BrainCircuit size={21}/></span><div><h2>{d.name||"Local model"}</h2><small>Case matching</small></div>
   <Pill value={d.active?"Active":"Inactive"}/></div>
  <div className="model-checks">{Object.entries({downloaded:"Downloaded",loaded:"Loaded",validated:"Integrity checked",active:"Active"}).map(([key,text])=>
   <span key={key}>{d[key]?<CheckCircle2 className="teal" size={15}/>:<Circle size={15}/>}{text}</span>)}</div>
  <div className="numbers">{Object.entries({Parameters:millions(d.parameters),Dimensions:d.dimension,Threshold:d.active&&d.registered_threshold!=null?Number(d.registered_threshold).toFixed(2):"—","Review limit":d.limit?d.limit+" cases":"—"}).map(([k,v])=><div key={k}><small>{k}</small><strong>{v??"—"}</strong></div>)}</div>
  <div className="between line"><small>{d.scoring?.label||"Matching unavailable"}</small>
   <button className="link" onClick={()=>pick({name:d.name||"Settings",parameters:d.parameters,threshold_requested:d.requested_threshold,registered_threshold:d.registered_threshold,metric:d.scoring?.label,description:d.message,source:d.provenance})}><Settings2 size={15}/>Details</button></div>
  {!d.active&&<p className="notice">{d.message} {d.missing_inputs?.join(", ")}</p>}
 </section>
 <section className="board stack"><h2>AI matching control</h2>
  <div className="line between"><strong>Matching status</strong><Pill value={release.data?.active?"Active":"Disabled"}/></div>
  <p>{release.data?.message||"Checking model availability..."}</p>
  {release.error?<p className="error" role="alert">{release.error}</p>:!release.data?<p>Checking settings...</p>:
   <button type="button" className={release.data.enabled?"button outline":"button"} disabled={busy} onClick={()=>changeMatching(!release.data!.enabled)}>{busy?"Updating...":release.data.enabled?"Disable AI matching":"Enable AI matching"}</button>}
  {message&&<p role="status" className="notice">{message}</p>}{problem&&<p role="alert" className="error">{problem}</p>}
 </section>
 <section className="board registry"><h2>Model registry</h2>
 {registry.error?<p className="error">{registry.error}</p>:!registry.data?.length?<Empty>{registry.data?"No registered models":"Loading…"}</Empty>:
 <table className="records"><thead><tr><th>Model</th><th>Parameters</th><th className="secondary">Dimensions</th><th>Status</th><th/></tr></thead>
 <tbody>{registry.data.map(r=><tr key={r.version} onClick={()=>pick(r)}><td><strong>{r.name}</strong></td><td>{millions(r.parameters)}</td><td className="secondary">{r.dimensions}</td>
 <td><Pill value={r.active&&d.active?"Active":r.active?"Registered":fmt(r.state)}/></td><td><button className="tool-icon" aria-label={"Details for "+r.name}><Ellipsis size={17}/></button></td></tr>)}</tbody></table>}
 </section>
 {d.pilot&&<small className="caution"><AlertTriangle size={15}/>Pilot threshold. Cross-age accuracy is unverified. Officers must check each match.</small>}
 {selected&&<Modal title={selected.name} close={()=>pick(undefined)}><Facts data={selected}/></Modal>}
 </>
}
