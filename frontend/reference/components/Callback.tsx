import {useState} from "react"
import {PhoneCall} from "lucide-react"
import {api,Row} from "../services/api"
import {refreshViews} from "../services/live"

const labels:Record<string,string>={
 NONE:"Need to speak to an officer?",
 REQUESTED:"Callback requested",
 ATTEMPTED:"An officer tried to reach you",
 REACHED:"An officer recorded successful contact",
 FOLLOW_UP:"An officer recorded a follow-up"
}

export default function Callback({report}:{report:Row}){
 const [busy,wait]=useState(false),[error,fail]=useState("")
 const detail=report.response
 if(!detail||report.update?.status==="VERIFIED")return null
 async function ask(){
  wait(true);fail("")
  try{await api("/reports/"+report.report_id+"/callback",{});refreshViews()}
  catch(e:any){fail(e.message)}finally{wait(false)}
 }
 return <section className="row" aria-label="Authority contact">
  {detail.state!=="NONE"&&<strong>{labels[detail.state]}</strong>}
  {detail.can_request&&<button className="link" type="button" disabled={busy} onClick={ask}><PhoneCall size={15}/> {busy?"Saving...":"Request a callback"}</button>}
  {!detail.network_available&&<small>No officer available yet.</small>}
  {error&&<p className="error" role="alert">{error}</p>}
 </section>
}
