import type { Metadata } from "next";
import "./globals.css";
export const metadata:Metadata={title:"VittiyaSpandan | The pulse of inclusion",description:"Synthetic decision support for meaningful banking access"};
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="en"><body>{children}</body></html>;}
