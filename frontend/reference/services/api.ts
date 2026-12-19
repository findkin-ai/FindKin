import {useState,useEffect} from "react"
export const base=process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1"
export type Account={user_id:string,full_name:string,email:string,phone_number:string,role:"USER"|"ADMIN"|"AUTHORITY",email_verified:boolean,phone_verified:boolean}
export type Stats={children_reported_missing:number,children_reunited_via_findkin:number}
export type Row=Record<string,any>
export const key=()=>crypto.randomUUID()
function connectionError(readOnly:boolean){
 const message=readOnly?"FindKin is temporarily unavailable.":"FindKin could not confirm your request. Check your account before trying again."
 return Object.assign(new Error(message),{code:"CONNECTION_ERROR",temporary:true})
}
export function retryDelay(error:any,attempt:number){
 return Math.min(60000,Math.max(1000*(error.retryAfter||0),3000*2**Math.min(attempt,3)))
}
export async function api<T=Row>(path:string,body?:unknown,method=body===undefined?"GET":"POST",purpose="",id:string=key()):Promise<T>{
 const headers:Record<string,string>={}
 if(purpose) headers["X-Purpose"]=purpose
 if(method!=="GET") Object.assign(headers,{"Content-Type":"application/json","X-FindKin":"1","Idempotency-Key":id})
 const readOnly=method==="GET"
 const controller=new AbortController()
 const timer=window.setTimeout(()=>controller.abort(),readOnly?12000:60000)
 let response:Response,result:any
 try{
  response=await fetch(base+path,{method,body:body===undefined?undefined:JSON.stringify(body),credentials:"include",cache:"no-store",headers,signal:controller.signal})
  result=await response.json().catch(()=>null)
 }catch{throw connectionError(readOnly)}
 finally{window.clearTimeout(timer)}
 if(!response.ok){
  const temporary=response.status>=500||[408,429].includes(response.status)
  const fallback=response.status===401?"Please sign in again.":temporary?connectionError(readOnly).message:"This request could not be completed."
  const fields=Array.isArray(result?.fields)?result.fields.join(", ").replaceAll("_"," "):""
  const message=typeof result?.message==="string"?result.message:fallback
  throw Object.assign(Error(message+(fields?" "+fields:"")),{code:result?.code,status:response.status,temporary,retryAfter:result?.retry_after,clock:result?.clock})
 }
 if(result==null)throw connectionError(readOnly)
 return result
}
export function useData<T=Row>(path:string, purpose="",rev=0){
 const [data,set]=useState<T>()
 const [error,fail]=useState("")
 useEffect(()=>{let current=true
  set(undefined); fail("")
  if(path) api<T>(path,undefined,"GET",purpose).then(v=>{if(current)set(v)}).catch(e=>{if(current)fail(e.message)})
  return ()=>{current=false}
 },[path,purpose,rev])
 return {data,error}
}
export function form(e:React.FormEvent<HTMLFormElement>){
 e.preventDefault()
 return Object.fromEntries(new FormData(e.currentTarget)) as Record<string,string>
}
export function submitPhoto(file:File,update:(n:number)=>void):Promise<Row>{
 return new Promise((resolve,reject)=>{
  const req=new XMLHttpRequest()
  req.open("POST",base+"/uploads")
  req.withCredentials=true
  req.setRequestHeader("X-FindKin","1")
  req.upload.onprogress=e=>update(e.lengthComputable?Math.round(e.loaded*100/e.total):5)
  req.onload=()=>{try{resolve(JSON.parse(req.responseText))}catch{reject()}}
  req.timeout=60000
  req.onerror=req.ontimeout=req.onabort=()=>reject()
  req.send(file)
 })
}
