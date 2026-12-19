"use client"
import {useEffect,useRef,useState} from "react"
import {ImagePlus,FolderOpen,ShieldCheck,ArrowRight,Info,Trash2} from "lucide-react"
import {compressPhoto,supported,MAX_GALLERY,THRESHOLD} from "../lib/demo-gallery.mjs"

type Photo = {name:string,blob:Blob}
function Preview({photo,label}:{photo:Photo,label:string}){
 const [url,setUrl]=useState("")
 useEffect(()=>{const next=URL.createObjectURL(photo.blob);setUrl(next);return()=>URL.revokeObjectURL(next)},[photo.blob])
 return url?<img src={url} alt={label}/>:null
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
   <div className="line between"><h2>Top 10 results</h2><strong>Matching disabled</strong></div>
   <button className="button" disabled>Search gallery <ArrowRight size={18}/></button>
   <p className="notice" role="status"><Info size={18}/> Live matching is unavailable. Gallery and query images are processed only in this browser. No server uploads or database storage; refreshing clears everything.</p>
   <div className="demo-metrics"><div><small>Gallery ready</small><strong>{gallery.length.toLocaleString()}</strong></div><div><small>Research threshold</small><strong>{THRESHOLD}</strong></div><div><small>Maximum results</small><strong>10</strong></div></div>
   <p>When matching is available, only scores above the approved threshold qualify and at most ten results are ranked by cosine similarity.</p>
   {(gallery.length>0||processing||query||queryBusy)&&<button type="button" className="button outline" onClick={()=>{clearGallery();clearQuery()}}>Clear all photos</button>}
   <small><ShieldCheck size={15}/> Only use photos of consenting adults. Similarity is not proof of identity or a probability.</small>
  </section>
 </main>
}
