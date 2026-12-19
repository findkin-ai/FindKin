import {useEffect,useState} from "react"
import {api} from "../services/api"
import {accepted} from "../lib/photos.mjs"
import type {Item} from "./Photos"

type Result={key:string,issues:Record<string,string>,error?:string}
type Response={issues:{position:number,message:string}[]}

// A check applies only to the exact ordered upload tokens, never to later replacements.
export function usePhotoSet(items:Item[],reportId?:string){
 const ids:string[]=accepted(items)
 const [attempt,retry]=useState(0)
 const [result,finish]=useState<Result>()
 const ready=ids.length===items.length&&ids.length>0&&(ids.length>1||!!reportId)
 const key=ready?JSON.stringify({photos:ids,report_id:reportId}):""
 useEffect(()=>{
  if(!key)return
  let current=true
  const timer=setTimeout(async()=>{
   try{
    const request=JSON.parse(key)
    const response=await api<Response>("/uploads/check-set",request)
    const issues:Record<string,string>={}
    for(const {position,message} of response.issues)issues[request.photos[position-1]]=message
    if(current)finish({key,issues})
   }catch(e:any){
    if(current)finish({key,issues:{},error:e.temporary?"Photo checks are unavailable. Your photos and details are still here.":e.message})
   }
  },80)
  return ()=>{current=false;clearTimeout(timer)}
 },[key,attempt])
 const state=result?.key===key?result:undefined
 const issues=state?.issues??{}
 const pending=Boolean(key&&!state)
 return {issues,error:state?.error,pending,blocked:pending||!!state?.error||Object.keys(issues).length>0,
  retry:()=>{finish(undefined);retry(n=>n+1)}}
}
