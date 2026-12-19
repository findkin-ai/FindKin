// This is guidance for choosing existing photos, never a pose or identity decision.
const views=[
 {angle:0,label:"Front",count:2},
 {angle:-45,label:"Left 45\u00b0"},
 {angle:45,label:"Right 45\u00b0"},
 {angle:-90,label:"Left 90\u00b0"},
 {angle:90,label:"Right 90\u00b0"}
]

function Portrait({angle}:{angle:number}){
 const profile=Math.abs(angle)===90,turn=Math.abs(angle)===45
 return <svg viewBox="0 0 48 48" width="44" height="44" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
  <g transform={angle<0?"translate(48 0) scale(-1 1)":undefined}>
   <path d="M6 44q1-7 12-10m12 0q11 3 12 10" />
   {profile?<><path d="M17 34v-5Q8 18 14 9Q20 1 30 6Q36 9 36 16l4 6-4 1q0 8-4 8h-4l2 3"/><path d="M22 18q-5-4-3 3l2 2M31 16h1"/></>:
   <><path d="M18 34v-4Q12 25 12 16C12 0 36 0 36 16Q36 29 25 33L18 30M30 31v3"/>
   <path d={turn?"M22 17h1m9 0h1m-4 0 2 5-3 1m-3 4h5M16 18q-5-4-4 3l3 3":"M18 17h1m10 0h1m-6 1-1 4h2m-4 5q3 2 6 0"}/></>}
  </g>
 </svg>
}

export default function PhotoGuide(){
 return <section className="photo-guide" aria-label="Recommended photo angles">
  <strong>Recommended views <span>(optional)</span></strong>
  <div>{views.map(view=><div key={view.angle}><Portrait angle={view.angle}/><span>{view.label}{view.count?" \u00d7 2":""}</span></div>)}</div>
  <p>One clear photo is enough. Other angles are optional. Only use photos you already have.</p>
 </section>
}
