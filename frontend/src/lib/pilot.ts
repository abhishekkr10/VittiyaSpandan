export type Ticket={id:string;area:string;token:string;cause:string;action:string;status:string;bc_id:string;created_at:string;sla_deadline_at:string;verification_event_id:string|null;episode_type:string;owner_type:string;rule_id:string;rule_reason:string;regulatory_track:string;first_failure_at:string;failed_attempts:number;resolved_at:string|null;sla_breached:boolean;escalation:string|null;synthetic_history:boolean};
export type Pilot={areas:{code:string;name:string;kind:string;accounts:number;stranded:number;open_episodes:number;service_score:number}[];tickets:Ticket[];bc:{id:string;cash:number;area:string}[]};
export type Summary={episodes:number;open:number;verified_restored:number;median_restoration_days:number|null;sla_breaches:number;open_past_sla:number;avg_failed_attempts:number|null;curve:{day:number;still_unresolved:number}[]};
export type Kpis={definition:string;overall:Summary;by_episode:Record<string,Summary>;by_owner:Record<string,Summary>;escalations:{id:string;area:string;owner:string;episode:string;days_open:number}[]};
export const causes:Record<string,string>={biometric_cluster:"Authentication failure (AePS)",bc_cash_out:"Cash unavailable at BC",apbs_desync:"DBT credit exception (APBS)",fto_rejected:"Wage payment rejected (MGNREGA)"};
export const owners:Record<string,string>={BC:"Business Correspondent",BANK_BRANCH:"Bank branch",SCHEME_OFFICIAL:"Scheme payment official"};
export const episodes:Record<string,string>={WITHDRAWAL:"Cash withdrawal",DBT_CREDIT:"DBT credit",WAGE_PAYMENT:"Wage payment"};
export const tracks:Record<string,string>={FIELD_SUPPORT:"Field support",RBI_TAT_REVIEW:"Bank review · RBI TAT categories",SCHEME_RECORD:"Scheme record correction"};
export const days=(n:number|null)=>n===null?"—":`${n} d`;
export const ist=(s:string)=>new Date(s+"Z").toLocaleString("en-IN",{timeZone:"Asia/Kolkata",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"});
import {handle} from "./engine";
// Hosted demo (NEXT_PUBLIC_ENGINE=browser) runs the same logic in the browser; locally it calls the FastAPI backend.
export const browserEngine=process.env.NEXT_PUBLIC_ENGINE==="browser";
export async function request<T>(path:string,body?:unknown):Promise<T>{if(browserEngine){await new Promise(r=>setTimeout(r,150));return handle(path,body) as T;}const r=await fetch((process.env.NEXT_PUBLIC_API_URL||"http://localhost:8000")+path,{...(body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}),signal:AbortSignal.timeout(15000),cache:"no-store"});if(!r.ok){const e=await r.json().catch(()=>({}));throw Error(typeof e.detail==="string"?e.detail:`Request failed (${r.status})`);}return r.json();}
