import * as React from "react"
import {clsx} from "clsx"

// Locally styled shadcn button pattern, deliberately native for form submission.
export const Button=React.forwardRef<HTMLButtonElement,React.ButtonHTMLAttributes<HTMLButtonElement>>(
 ({className,...props},ref)=><button ref={ref} className={clsx("button inline-flex items-center justify-center",className)} {...props}/>)
Button.displayName="Button"
