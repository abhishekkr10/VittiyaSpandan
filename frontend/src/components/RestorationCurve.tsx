"use client";
import {ResponsiveContainer,LineChart,Line,XAxis,YAxis,CartesianGrid,Tooltip} from "recharts";
import type {Summary} from "@/lib/pilot";
const colors:Record<string,string>={WITHDRAWAL:"#2f6f57",DBT_CREDIT:"#b0843c",WAGE_PAYMENT:"#9b4929"};
export default function RestorationCurve({series}:{series:Record<string,Summary>}){
 const keys=Object.keys(series).filter(k=>series[k].curve.length>1);

 return <div style={{width:"100%",height:250}} aria-label="Kaplan-Meier curve: share of episodes still unresolved by day"><ResponsiveContainer><LineChart margin={{top:10,right:20,bottom:18,left:0}}><CartesianGrid stroke="#eef1ea" vertical={false}/><XAxis type="number" dataKey="day" domain={[0,"dataMax"]} tick={{fontSize:10,fill:"#6b7a66"}} label={{value:"Days since first failure",position:"insideBottom",offset:-10,fontSize:10,fill:"#6b7a66"}} allowDuplicatedCategory={false}/><YAxis domain={[0,1]} tickFormatter={v=>`${Math.round(v*100)}%`} tick={{fontSize:10,fill:"#6b7a66"}} width={42}/><Tooltip formatter={(v)=>`${Math.round(Number(v)*100)}% still unresolved`} labelFormatter={l=>`Day ${l}`}/>{keys.map(k=><Line key={k} data={series[k].curve} dataKey="still_unresolved" name={k} type="stepAfter" stroke={colors[k]} strokeWidth={2.4} dot={false} isAnimationActive={false}/>)}</LineChart></ResponsiveContainer></div>;
}
