"use client"
import {useEffect,useRef,useState} from "react"
import {ImagePlus,FolderOpen,ShieldCheck,ArrowRight,Info,Trash2} from "lucide-react"
import {compressPhoto,supported,MAX_GALLERY,THRESHOLD,topMatches} from "../lib/demo-gallery.mjs"

type Photo = {name:string,blob:Blob}
function Preview({photo,label}:{photo:Photo,label:string}){
 const [url,setUrl]=useState("")
 useEffect(()=>{const next=URL.createObjectURL(photo.blob);setUrl(next);return()=>URL.revokeObjectURL(next)},[photo.blob])
 return url?<img src={url} alt={label}/>:null
}
async function features(api:string,photo:Photo,signal:AbortSignal){
  const response=await fetch(api+"/features",{method:"POST",headers:{"X-FindKin":"1","Content-Type":"image/jpeg"},body:photo.blob,signal})
  const data=await response.json()
  if(data.code==="NO_USABLE_FACE"||data.code==="MULTIPLE_FACES"||data.code==="INVALID_IMAGE")return null
  if(!response.ok||!Array.isArray(data.vector))throw new Error(data.message||"Local model is unavailable.")
  return Float32Array.from(data.vector as number[])
 }
export default function Demo(){
 const [query,setQuery]=useState<Photo>(),[gallery,setGallery]=useState<Photo[]>([])
 const [progress,setProgress]=useState({done:0,total:0,accepted:0,skipped:0})
 const [processing,setProcessing]=useState(false),[queryBusy,setQueryBusy]=useState(false),[error,setError]=useState(""),[queryError,setQueryError]=useState("")
 const epoch=useRef(0),queryEpoch=useRef(0)
 useEffect(()=>()=>{epoch.current++;queryEpoch.current++},[])
 async function chooseQuery(file?:File){
  if(!file)return
  const id=++queryEpoch.current;setQueryBusy(true);setQueryError("")
  try{const blob=await compressPhoto(file) as Blob;if(queryEpoch.current===id)setQuery({name:file.name,blob})}
  catch{if(queryEpoch.current===id)setQueryError("Choose a readable JPEG, PNG or WebP image under 30 MB.")}
  finally{if(queryEpoch.current===id)setQueryBusy(false)}
 }
 async function addFiles(files:FileList|null){
  if(!files?.length||processing)return
  const selected=Array.from(files),images=selected.filter(supported)
  setError("")
  if(!images.length){setError("No supported JPEG, PNG or WebP images in this selection.");return}
  if(gallery.length+images.length>MAX_GALLERY){setError("A gallery can contain up to 10,000 images. Choose fewer photos or clear the gallery.");return}
  const id=++epoch.current,added:Photo[]=[]
  let skipped=selected.length-images.length
  setProcessing(true);setProgress({done:0,total:images.length,accepted:0,skipped})
  for(let i=0;i<images.length;i++){
   if(epoch.current!==id)return
   const f=images[i]
   try{const blob=await compressPhoto(f) as Blob;if(epoch.current!==id)return;added.push({name:f.webkitRelativePath||f.name,blob})}
   catch{skipped++}
   if((i+1)%10===0||i+1===images.length){
    setProgress({done:i+1,total:images.length,accepted:added.length,skipped})
    await new Promise(resolve=>setTimeout(resolve,0))
   }
  }
  if(epoch.current!==id)return
  setGallery(old=>[...old,...added]);setProcessing(false)
  if(!added.length)setError("None of these images could be processed. Try readable photos under 30 MB.")
 }
 function clearGallery(){epoch.current++;setGallery([]);setProcessing(false);setProgress({done:0,total:0,accepted:0,skipped:0});setError("")}
 function clearQuery(){queryEpoch.current++;setQuery(undefined);setQueryBusy(false);setQueryError("")}
 const [available,setAvailable]=useState(false),[consent,setConsent]=useState(false)
 const [searching,setSearching]=useState(false)
 const [indexed,setIndexed]=useState(0),[indexError,setIndexError]=useState("")
 const [indexAttempt,setIndexAttempt]=useState(0)
 const embeddings=useRef(new Map<Photo,Float32Array|null>())
 const [outcome,setOutcome]=useState<{results:{photo:Photo,similarity:number}[],skipped:number}>()
 const [searchError,setSearchError]=useState("")
 const api=useRef("")
 const currentSearch=useRef<AbortController|null>(null)
 useEffect(()=>{
  const host=window.location.hostname
  if(host!=="localhost"&&host!=="127.0.0.1")return
  api.current="/api/demo"
  const controller=new AbortController()
  fetch(api.current+"/status",{signal:controller.signal}).then(r=>r.ok?r.json():null).then(data=>setAvailable(data?.available===true)).catch(()=>{})
  return ()=>{controller.abort();currentSearch.current?.abort()}
 },[])
 useEffect(()=>{
  currentSearch.current?.abort()
  setOutcome(undefined);setSearchError("")
 },[query,gallery,consent])
 useEffect(()=>{
  const cache=embeddings.current
  if(!available||!consent||!gallery.length){
   cache.clear()
   setIndexed(0)
   setIndexError("")
   return
  }
  const controller=new AbortController()
  const {signal}=controller
  setIndexed(cache.size)
  setIndexError("")
  async function indexGallery(){
   try{
    for(const photo of gallery){
     if(signal.aborted)return
     if(cache.has(photo))continue
     const vector=await features(api.current,photo,signal)
     if(signal.aborted)return
     cache.set(photo,vector)
     if(cache.size%10===0||cache.size===gallery.length)setIndexed(cache.size)
    }
   }catch(error){
    if(signal.aborted)return
    setIndexed(cache.size)
    setIndexError(error instanceof Error?error.message:"Gallery preparation failed.")
   }
  }
  void indexGallery()
  return ()=>controller.abort()
 },[available,consent,gallery,indexAttempt])
 async function search(){
  if(!available||!consent||!query||!gallery.length||embeddings.current.size!==gallery.length||currentSearch.current)return
  const controller=new AbortController()
  currentSearch.current=controller
  setSearching(true);setOutcome(undefined);setSearchError("")
  try{
   const reference=await features(api.current,query,controller.signal)
   if(!reference)throw new Error("Choose a query photo with one clear face.")
   let skipped=0
   const scored:{photo:Photo,similarity:number}[]=[]
   for(const photo of gallery){
    const vector=embeddings.current.get(photo)
    if(vector){
     const similarity=reference.reduce((sum,value,i)=>sum+value*vector[i],0)
     scored.push({photo,similarity:Math.min(1,similarity)})
    }else skipped++
   }
   if(!controller.signal.aborted)setOutcome({results:topMatches(scored),skipped})
  }catch(error){if(!controller.signal.aborted)setSearchError(error instanceof Error?error.message:"Search failed.")}
  finally{currentSearch.current=null;setSearching(false)}
 }
 const total=gallery.reduce((sum,p)=>sum+p.blob.size,0)
 const average=gallery.length?total/gallery.length:0
 return <main id="main" className="wrap desk demo-page demo-gallery-page">
  <div className="demo-intro"><h1>Find a matching photo</h1><p>Choose one query image and search a temporary gallery of up to 10,000 photos. No sign-in or report form.</p></div>
  <div className="demo-photos demo-gallery-layout">
   <section className="card stack demo-photo"><h2>Query photo</h2><label className="demo-upload">{query?<Preview photo={query} label="Query photo preview"/>:<><ImagePlus size={34}/><strong>Select a photo</strong><small>JPEG, PNG or WebP · max 30 MB</small></>}
    <input aria-label="Query photo" type="file" accept="image/jpeg,image/png,image/webp" disabled={queryBusy} onChange={e=>{void chooseQuery(e.target.files?.[0]);e.target.value=""}}/></label>
    {queryBusy&&<p role="status">Compressing query…</p>}{queryError&&<p className="error" role="alert">{queryError}</p>}
    {query&&<><small className="demo-file-name">{query.name} · {(query.blob.size/1000).toFixed(1)} KB</small><button type="button" className="link" onClick={clearQuery}>Remove query photo</button></>}
   </section>
   <section className="card stack demo-photo">
    <div className="line between"><h2>Temporary gallery</h2><strong>{gallery.length.toLocaleString()} / 10,000</strong></div>
    <div className="demo-gallery-pickers">
     <label className="demo-picker"><ImagePlus size={25}/><strong>Select images</strong><small>Multiple files</small><input aria-label="Select gallery images" type="file" multiple accept="image/jpeg,image/png,image/webp" disabled={processing} onChange={e=>{void addFiles(e.target.files);e.target.value=""}}/></label>
     <label className="demo-picker"><FolderOpen size={25}/><strong>Select folder</strong><small>Include subfolders</small><input aria-label="Select gallery folder" type="file" multiple ref={el=>{el?.setAttribute("webkitdirectory","")}} disabled={processing} onChange={e=>{void addFiles(e.target.files);e.target.value=""}}/></label>
    </div>
    <div className="demo-gallery-stats"><div><small>Compressed size</small><strong>{(total/1000000).toFixed(2)} MB</strong></div><div><small>Average photo</small><strong>{gallery.length?(average/1000).toFixed(1)+" KB":"—"}</strong></div></div>
    {progress.total>0&&<div className="stack" role="status"><progress max={progress.total} value={progress.done}/><small>{processing?"Processing":"Processed"} {progress.done.toLocaleString()} / {progress.total.toLocaleString()} · {progress.accepted.toLocaleString()} ready · {progress.skipped.toLocaleString()} skipped</small></div>}
    {error&&<p className="error" role="alert">{error}</p>}
    {gallery.length>0&&<div className="demo-gallery-preview">{gallery.slice(0,12).map((p,i)=><div key={i} title={p.name}><Preview photo={p} label={"Gallery photo "+(i+1)}/></div>)}{gallery.length>12&&<span>+{(gallery.length-12).toLocaleString()} more</span>}</div>}
    {(gallery.length>0||processing)&&<button type="button" className="link" onClick={clearGallery}><Trash2 size={16}/> {processing?"Cancel and clear gallery":"Clear gallery"}</button>}
    <small>Compression targets 15 KB per image (maximum 20 KB); naturally smaller images stay smaller.</small>
   </section>
  </div>
  <section className="card stack demo-result">
   <div className="line between"><h2>Top 10 results</h2><strong>{available?"Local model available":"Matching disabled"}</strong></div>
   {available&&<label><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/> I have permission to use these photos of consenting adults.</label>}
   <button className="button" disabled={!available||!consent||!query||!gallery.length||indexed!==gallery.length||processing||queryBusy||searching} onClick={()=>void search()}>Search gallery <ArrowRight size={18}/></button>
   {available&&consent&&indexed<gallery.length&&!indexError&&<p role="status">Preparing gallery: {indexed.toLocaleString()} of {gallery.length.toLocaleString()} photos.</p>}
   {indexError&&<p className="error" role="alert">{indexError} <button type="button" className="link" onClick={()=>setIndexAttempt(attempt=>attempt+1)}>Resume preparing gallery</button></p>}
   {searching&&<p role="status">Searching the prepared gallery. <button className="link" onClick={()=>currentSearch.current?.abort()}>Cancel search</button></p>}
   {searchError&&<p role="alert" className="error">{searchError}</p>}
   {outcome&&<div role="status">
    {outcome.results.length?<ol>{outcome.results.map((result,index)=><li key={index}>
     <figure style={{margin:"0 0 16px"}}>
      <div className="demo-gallery-preview">
       <div><Preview photo={result.photo} label={`Matched photo ${index+1}`}/></div>
      </div>
      <figcaption>{result.photo.name} · {result.similarity.toFixed(4)}</figcaption>
     </figure>
    </li>)}</ol>:<p>No photos passed the research threshold.</p>}
    {outcome.skipped>0&&<p>{outcome.skipped.toLocaleString()} photos skipped because a single usable face could not be found.</p>}
   </div>}
   <p className="notice" role="status"><Info size={18}/> {available?"The local model prepares each gallery photo once. Photos and embeddings are kept in this tab’s memory.":"Gallery preview mode. Add a compatible local encoder as described in the models README to search by similarity."} Refreshing clears the photos, embeddings and results.</p>
   <div className="demo-metrics"><div><small>Gallery ready</small><strong>{gallery.length.toLocaleString()}</strong></div><div><small>Research threshold</small><strong>{THRESHOLD}</strong></div><div><small>Maximum results</small><strong>10</strong></div></div>
   <p>For this research demo, only scores above the pairwise threshold qualify and at most ten results are ranked by cosine similarity.</p>
   {(gallery.length>0||processing||query||queryBusy)&&<button type="button" className="button outline" onClick={()=>{clearGallery();clearQuery()}}>Clear all photos</button>}
   <small><ShieldCheck size={15}/> Only use photos of consenting adults. Similarity is not proof of identity or a probability.</small>
  </section>
 </main>
}
