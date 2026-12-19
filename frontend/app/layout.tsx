import "./style.css"
import "./workspace.css"
import "./findkin.css"
import type { ReactNode } from "react"
export const metadata={ title:"FindKin · Local research demo", robots:"noindex,nofollow" }
export default function Layout({children}:{children:ReactNode}){
 return <html lang="en"><body>{children}</body></html>
}
