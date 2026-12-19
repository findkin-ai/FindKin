import type {Row} from "../services/api"

const fields=["full_name","gender","age_at_event","clothing_description","distinguishing_marks","additional_details"] as const

export function knownDetails(data:FormData){
 const values:Row={}
 for(const key of fields){
  const value=data.get(key)
  if(typeof value==="string"&&value.trim())values[key]=key==="age_at_event"?Number(value):value.trim()
 }
 return values
}

export function FoundFollowup({report}:{report:Row}){
 const blank=(key:string)=>report[key]==null||(key==="gender"&&report.gender==="UNKNOWN")
 if(!fields.some(blank))return null
 return <details className="found-fields">
  <summary>Add details you know (optional)</summary>
  <p>Leave anything you do not know blank. Your original date and location are saved.</p>
  <div className="fields">
   {blank("full_name")&&<label>Name if known<input name="full_name" maxLength={150} autoComplete="off"/></label>}
   {blank("age_at_event")&&<label>Estimated age<input name="age_at_event" type="number" min={0} max={125}/></label>}
   {blank("gender")&&<label>Gender<select name="gender"><option value="">Unknown</option><option value="MALE">Male</option><option value="FEMALE">Female</option></select></label>}
   {blank("clothing_description")&&<label>Clothing<input name="clothing_description" maxLength={600}/></label>}
   {blank("distinguishing_marks")&&<label>Distinguishing marks<input name="distinguishing_marks" maxLength={600}/></label>}
  </div>
  {blank("additional_details")&&<label>Additional details<textarea name="additional_details" maxLength={1500}/></label>}
 </details>
}
