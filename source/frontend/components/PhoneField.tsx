import {useId,useState} from "react"
import {ChevronDown} from "lucide-react"

const codes=`
US1 CA1 AG1 AI1 AS1 BB1 BM1 BS1 DM1 DO1 GD1 GU1 JM1 KN1 KY1 LC1 MP1 MS1 PR1 SX1 TC1 TT1 VC1 VG1 VI1
RU7 KZ7 EG20 ZA27 GR30 NL31 BE32 FR33 ES34 HU36 IT39 RO40 CH41 AT43 GB44 DK45 SE46 NO47 PL48 DE49
PE51 MX52 CU53 AR54 BR55 CL56 CO57 VE58 MY60 AU61 ID62 PH63 NZ64 SG65 TH66 JP81 KR82 VN84 CN86 TR90 IN91 PK92 AF93 LK94 MM95 IR98
SS211 MA212 EH212 DZ213 TN216 LY218 GM220 SN221 MR222 ML223 GN224 CI225 BF226 NE227 TG228 BJ229 MU230 LR231 SL232 GH233 NG234 TD235 CF236 CM237 CV238 ST239 GQ240 GA241 CG242 CD243 AO244 GW245 IO246 AC247 SC248 SD249 RW250 ET251 SO252 DJ253 KE254 TZ255 UG256 BI257 MZ258 ZM260 MG261 RE262 YT262 ZW263 NA264 MW265 LS266 BW267 SZ268 KM269 SH290 TA290 ER291 AW297 FO298 GL299
GI350 PT351 LU352 IE353 IS354 AL355 MT356 CY357 FI358 AX358 BG359 LT370 LV371 EE372 MD373 AM374 BY375 AD376 MC377 SM378 VA39 UA380 RS381 ME382 XK383 HR385 SI386 BA387 MK389 CZ420 SK421 LI423 GG44 IM44 JE44 SJ47
FK500 BZ501 GT502 SV503 HN504 NI505 CR506 PA507 PM508 HT509 GP590 BL590 MF590 BO591 GY592 EC593 GF594 PY595 MQ596 SR597 UY598 CW599 BQ599
TL670 NF672 BN673 NR674 PG675 TO676 SB677 VU678 FJ679 PW680 WF681 CK682 NU683 WS685 KI686 NC687 TV688 PF689 TK690 FM691 MH692 CC61 CX61
KP850 HK852 MO853 KH855 LA856 BD880 TW886 MV960 LB961 JO962 SY963 IQ964 KW965 SA966 YE967 OM968 PS970 AE971 IL972 BH973 QA974 BT975 MN976 NP977 TJ992 TM993 AZ994 GE995 KG996 UZ998
`.trim().split(/\s+/)
const names=new Intl.DisplayNames(["en"],{type:"region"})
const regions=codes.map(c=>({iso:c.slice(0,2),dial:"+"+c.slice(2),label:names.of(c.slice(0,2))!}))
const options=[...regions].sort((a,b)=>a.label.localeCompare(b.label,"en"))
function split(value:string){
 const clean=value.replace(/[\s().-]/g,"").replace(/^00/,"+")
 const country=regions.find(c=>clean.startsWith(c.dial))
 return {country,number:country?clean.slice(country.dial.length):value}
}

export function PhoneField({name="phone_number",value="",label="Phone number"}:{name?:string,value?:string,label?:string}){
 const id=useId()
 const initial=split(value)
 const [country,select]=useState(initial.country??regions.find(c=>c.iso==="PK")!)
 const [number,set]=useState(initial.number)
 const local=number.replace(/[\s().-]/g,"")
 const normalized=local.startsWith("+")?local:country.dial+(["PK","GB","AU","BD","NZ","ZA","LK","AE","SA","FR","DE","NL","IE","TR","JP","IN"].includes(country.iso)?local.replace(/^0/,""):local)
 return <div className="phone-field">
  <label htmlFor={id}>{label}</label>
  <div className="phone-parts">
   <div className="phone-prefix">
    <span aria-hidden="true">{country.iso} {country.dial}</span><ChevronDown size={14} aria-hidden="true"/>
    <select aria-label={label+" country code"} title={country.label} value={country.iso}
     onChange={e=>select(regions.find(c=>c.iso===e.target.value)!)}>
     {options.map(c=><option key={c.iso} value={c.iso}>{c.label} ({c.dial})</option>)}
    </select>
   </div>
   <input id={id} type="tel" inputMode="tel" autoComplete="tel-national" required maxLength={32}
    value={number} placeholder={country.iso==="PK"?"300 1234567":"Local number"}
    onChange={e=>{
     const next=split(e.target.value)
     if(next.country)select(next.country)
     set(next.number)
    }}/>
  </div>
  <input type="hidden" name={name} value={normalized}/>
 </div>
}
