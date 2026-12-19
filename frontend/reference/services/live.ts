import {useEffect,useState,useSyncExternalStore} from "react"
import {api,base,Row} from "./api"

// One authenticated event stream per tab. It carries no case content.
// A fresh scoped read always decides what may be displayed.
const listeners=new Set<()=>void>()
let source:EventSource|undefined, version=0, timer:number|undefined
let loggingOut=false
export function refreshViews(){
 version++
 listeners.forEach(listener=>listener())
}
function connect(){
 if(loggingOut||document.hidden||source||!listeners.size||typeof EventSource==="undefined")return
 source=new EventSource(base+"/updates",{withCredentials:true})
 source.onmessage=refreshViews
 source.addEventListener("revoked",()=>{
  if(loggingOut)return
  source?.close()
  source=undefined
  const account=location.pathname.split("/")[1]
  location.replace("/login/"+(["admin","authority"].includes(account)?account:"user"))
 })
 source.addEventListener("unavailable",refreshViews)
 source.onerror=refreshViews
}
function stop(){
 source?.close()
 source=undefined
}
// A session invalidation from our own logout must not race the landing page.

function visibility(){
 if(document.hidden)stop()
 else{refreshViews();connect()}
}
function subscribe(listener:()=>void){
 listeners.add(listener)
 if(listeners.size===1){
  connect()
  document.addEventListener("visibilitychange",visibility)
  window.addEventListener("pagehide",stop)
  window.addEventListener("pageshow",visibility)
  timer=window.setInterval(()=>{
   if(document.hidden)return
   if(source?.readyState===2)stop()
   connect()
   refreshViews()
  },15000)
 }
 return ()=>{
  listeners.delete(listener)
  if(!listeners.size){
   stop()
   clearInterval(timer)
   document.removeEventListener("visibilitychange",visibility)
   window.removeEventListener("pagehide",stop)
   window.removeEventListener("pageshow",visibility)
  }
 }
}
const read=()=>version
export function useUpdates(){
 return useSyncExternalStore(subscribe,read,()=>0)
}
export function useLiveData<T=Row>(path:string,purpose="",revision=0){
 const tick=useUpdates()
 const [view,set]=useState<{key:string,data?:T,error?:string}>({key:""})
 const key=path+"|"+purpose
 useEffect(()=>{
  if(!path)return
  let active=true
  api<T>(path,undefined,"GET",purpose).then(data=>{
   if(active)set({key,data})
  }).catch(e=>{
   if(active)set({key,error:e.message})
  })
  return ()=>{active=false}
 },[key,path,purpose,revision,tick])
 return {data:key===view.key?view.data:undefined,error:key===view.key?(view.error??""):""}
}
