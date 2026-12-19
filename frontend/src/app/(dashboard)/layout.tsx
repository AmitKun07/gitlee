import Link from "next/link";
const links=[["Overview","/"],["Compare","/compare"],["Analytics","/analytics"],["Profile","/profile"]];
export default function DashboardLayout({children}:{children:React.ReactNode}) { return <div className="shell"><aside><h2>Gitlee</h2><small>DEVELOPER INTELLIGENCE</small><nav>{links.map(([name,url])=><Link key={url} href={url}>{name}</Link>)}</nav><div className="aside-note">Connect your developer profiles to get started.</div></aside><main><header><span>Workspace / Overview</span><button>Connect profiles</button></header>{children}</main></div> }
