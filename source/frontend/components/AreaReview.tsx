import {Row} from "../services/api"

export default function RelatedReports({rows}:{rows:Row[]}){
 if(!rows?.length)return null
 return <section className="card stack">
  <h2>Other reports in this area</h2>
  <p>These reports use the same location text. Check the dates and evidence independently. A shared location does not establish a person's identity.</p>
  {rows.map((item:Row)=><a key={item.case_id} className="listrow" href={"/authority/cases/"+item.case_id}>
   <strong>{item.kind==="FOUND"?"Found":"Missing"} &middot; {item.case_id.slice(0,8)}</strong>
   <span>{item.precision==="APPROXIMATE"?"Around ":""}{item.day||"Date unknown"}</span>
  </a>)}
 </section>
}
