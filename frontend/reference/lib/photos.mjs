export function accepted(items){return items.filter(p=>p.state==="QUALITY_CHECKED").map(p=>p.token)}
export function subjectChecks(items){
 return items.filter(p=>p.state==="QUALITY_CHECKED"&&p.answer).map(p=>({upload_id:p.token,answer:p.answer}))
}
export function complete(items,confirm){
 return items.length>0&&items.length<=5&&items.every(p=>p.state==="QUALITY_CHECKED"&&(!confirm||["SAME","UNSURE"].includes(p.answer)))
}
export function dateFields(fields,now=new Date(),zone="",earliest="1900-01-01"){
 const precision=fields.event_time_precision
 let stamp=fields.event_datetime
 if(precision==="UNKNOWN")stamp=null
 else if(!stamp)throw Error("Select the date of the event.")
 else {
  const exact=precision==="EXACT"
  const value=new Date(exact?stamp:stamp+"T00:00:00Z")
  if(!Number.isFinite(value.getTime())||(exact?dateMaximum(true,value)!==stamp:value.toISOString().slice(0,10)!==stamp))
   throw Error("Enter a valid date and time.")
  if(exact?value>now:stamp>dateMaximum(false,now,zone))throw Error("The date and time cannot be in the future.")
  if((exact?dateMaximum(false,value,zone):stamp)<earliest)throw Error("Choose a date on or after "+earliest+".")
  if(exact)stamp=value.toISOString()
 }
 return {event_time_precision:precision,event_datetime:stamp}
}
export function dateMaximum(exact,now=new Date(),zone=""){
 if(!exact&&zone)return new Intl.DateTimeFormat("sv-SE",{timeZone:zone,year:"numeric",month:"2-digit",day:"2-digit"}).format(now)
 const local=new Date(now.getTime()-now.getTimezoneOffset()*60000)
 return local.toISOString().slice(0,exact?16:10)
}
export function move(items,i,delta){
 const list=items.slice(),j=i+delta
 if(j>=0&&j<list.length)[list[i],list[j]]=[list[j],list[i]]
 return list
}
export function finalize(fields,photos,manual,now=new Date(),zone="",earliest="1900-01-01"){
 const out={...fields,...dateFields(fields,now,zone,earliest),consent:fields.consent==="on",manual_intake:manual,matching_consent:!manual&&fields.matching_consent==="on",photos:manual?[]:accepted(photos),photo_checks:manual?[]:subjectChecks(photos)}
 for(const key of ["full_name","clothing_description","distinguishing_marks","additional_details","relationship"])out[key]=out[key]||null
 out.age_at_event=fields.age_at_event?Number(fields.age_at_event):null
 out.is_child=fields.is_child===""?null:fields.is_child==="yes"
 return out
}
