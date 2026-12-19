export default {
  poweredByHeader:false,
  ...(process.env.FINDKIN_STANDALONE==="1"?{output:"standalone"}:{}),
  images:{unoptimized:true},
  async headers(){return [{source:"/:path*",headers:[
    {key:"Cache-Control",value:"private, no-store"},
    {key:"Referrer-Policy",value:"no-referrer"},
    {key:"Permissions-Policy",value:"camera=(), microphone=(), geolocation=(), payment=()"},
    {key:"X-Frame-Options",value:"DENY"},
    {key:"X-Content-Type-Options",value:"nosniff"}]}]}
}
