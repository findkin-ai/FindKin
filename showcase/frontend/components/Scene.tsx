import art from "../app/home-art-optimized.webp"

// The supplied artwork is a landscape design sheet. Only its illustration is in
// this SVG viewport. Text, navigation, actions and statistics are native HTML.
export default function Scene(){
 return <svg className="scene" viewBox="1040 159 778 575" aria-hidden="true" focusable="false">
  <defs>
   <clipPath id="family-art">
    <path d="M1197 270 Q1427 75 1657 265 L1673 284 Q1727 278 1755 327 L1705 327 Q1724 350 1740 395 L1750 372 Q1760 406 1780 438 L1767 436 Q1782 475 1794 492 L1780 490 Q1790 521 1805 546 Q1800 549 1793 546 C1801 660 1726 720 1618 721 H1243 C1113 718 1049 646 1070 530 L1053 532 Q1068 508 1082 473 L1066 474 Q1086 441 1095 415 L1083 417 Q1100 389 1113 345 L1129 386 Q1143 338 1166 308 H1102 Q1134 262 1197 270Z"/>
   </clipPath>
   <radialGradient id="sun-glow"><stop stopColor="#fff7c8" stopOpacity=".36"/><stop offset="1" stopColor="#fff5bb" stopOpacity="0"/></radialGradient>
  </defs>
  <image href={art.src} x="1040" y="159" width="778" height="575" preserveAspectRatio="none" clipPath="url(#family-art)"/>
  <circle className="sun-glow" cx="1429" cy="267" r="89" fill="url(#sun-glow)"/>
 </svg>
}
