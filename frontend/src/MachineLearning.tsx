import {useState} from "react"
import {useQuery,useQueryClient,useMutation} from "@tanstack/react-query"
import {BrainCircuit,RefreshCw} from "lucide-react"
import {Applications} from "./ExplorerFilters"
import {istDate} from "./api/explorer"
import "./dashboard.css"
import "./ml.css"

type Metrics={flagged:number;episodes?:number;detected_episodes?:number;positives?:number;precision?:number;recall?:number;f1?:number;false_positive_rate?:number;mean_delay_seconds?:number}
type Evaluation={training:number;holdout:number;last_training:string;first_test:string;last_test:string;sklearn:string;threshold:number;dataset:string|null;forest:Metrics;baseline:Metrics;hybrid?:Metrics;features_used:string[]}
type Version={id:number;created_at:string;cursor:string;scored:number;last_score:number|null;evaluation:Evaluation}
type Status={state:string;available:number;minimum:number;trainer_available:boolean;model:Version|null;error:string|null;checked_at:string|null}
type Finding={id:number;anomaly_type:string;model_version:number;severity:string;detected_at:string;window_start:string;anomaly_score:number;description:string;evidence_json:{threshold:number;dataset:string|null;deviations:{feature:string;actual:number;baseline:number;z:number|null}[];values:Record<string,number|null>}}
const date=(value:string)=>istDate(value).replace("T"," ")+" IST"
const fmt=(n?:number|null)=>n==null?"—":n.toLocaleString("en-IN",{maximumFractionDigits:4})

async function api<T>(path:string,app:string,train=false,signal?:AbortSignal):Promise<T>{
const res=await fetch("/api/v1/"+path+(path.includes("?")?"&":"?")+"application_id="+app,{
method:train?"POST":"GET",body:train?"{}":undefined,headers:train?{"X-LogMind-Request":"1","Content-Type":"application/json"}:{},
cache:"no-store",signal:signal??AbortSignal.timeout(180000)})
if(res.status===401)window.location.replace("/login")
if(!res.headers.get("content-type")?.includes("application/json"))throw Error("Model service unavailable.")
const data=await res.json()
if(!res.ok)throw Error(data.detail??"Model request failed.")
return data
}

function EvaluationPanel({ev,active=false}:{ev:Evaluation;active?:boolean}){
return <>
{ev.dataset&&<p className="synthetic">Synthetic benchmark · {ev.dataset}. These measurements do not estimate production accuracy.</p>}
<p>{ev.training} training minutes through {date(ev.last_training+"Z")} · {ev.holdout} later test minutes</p>
<p>{ev.features_used.length} measured features · Scikit-learn {ev.sklearn} · Forest threshold {fmt(ev.threshold)}</p>
<div className="dash-scroll" tabIndex={0}><table><thead><tr>{["Method","Flagged","Precision","Recall","F1","False positive rate","Episodes detected","Mean delay (s)"].map(t=><th key={t}>{t}</th>)}</tr></thead>
<tbody>{[ev.forest,ev.baseline,...(ev.hybrid?[ev.hybrid]:[])].map((m,i)=><tr key={i}><td>{["Isolation Forest","3σ baseline",active?"Hybrid (active)":"Hybrid"][i]}</td><td>{m.flagged}</td><td>{fmt(m.precision)}</td><td>{fmt(m.recall)}</td><td>{fmt(m.f1)}</td><td>{fmt(m.false_positive_rate)}</td><td>{m.episodes==null?"—":m.detected_episodes+"/"+m.episodes}</td><td>{fmt(m.mean_delay_seconds)}</td></tr>)}</tbody></table></div>
{ev.hybrid?<p>Hybrid alerts flag changes beyond both the observed range and 3σ, or high forest scores supported by two distinct signals above 2σ. A change to a constant signal also qualifies.</p>:<p>Legacy forest model. Train again to enable hybrid alerts.</p>}
{active && ev.baseline.f1!=null && (ev.hybrid??ev.forest).f1!=null && ev.baseline.f1>((ev.hybrid??ev.forest).f1??0) && <p>The baseline scored higher than the active detector. Review missed episodes before relying on alerts.</p>}
<p>{ev.forest.positives==null?"No complete ground truth. Only flag counts are available.":ev.forest.positives+" labeled anomalous minutes. Delay measures time to the end of the first flagged minute per detected episode."}</p>
</>
}

function hint(feature?:string){
if(!feature)return "Review nearby log events for changes across several signals."
if(["average_ms","p95_ms","db_latency_ms"].includes(feature))return "Compare endpoint timings with database latency and timeout logs."
if(feature.includes("percent"))return "Check resource samples alongside traffic and recent deployment changes."
if(["log_count","request_rate"].includes(feature))return "Compare request volume with service heartbeats and ingestion gaps."
return "Inspect the most frequent error fingerprints and related traces for this minute."
}
function Timeline({app,user}:{app:string;user:number}){
const [pages,set]=useState<number[]>([])
const before=pages.at(-1)
const {data,error}=useQuery({queryKey:["ml",user,app,"findings",before],
queryFn:({signal})=>api<Finding[]>("anomalies"+(before?"?before_id="+before:""),app,false,signal),refetchInterval:15000,retry:false})
return <section className="dash-panel"><div className="dash-head"><h2>Anomaly timeline</h2><a href={"/alerts?application_id="+app}>Configure alerts →</a></div>
{error?<p role="alert">{error.message}</p>:!data?<p>Loading detections…</p>:!data.length?<p>No detections on this page. Only completed minutes after the model’s evaluation period are scored.</p>:data.map(d=><details key={d.id}><summary>{date(d.window_start)} · {d.description} · Forest score {fmt(d.anomaly_score)}</summary>
<p>{d.severity} · Detected {date(d.detected_at)} · v{d.model_version} · {d.anomaly_type.replaceAll("_"," ")} · Forest threshold {fmt(d.evidence_json.threshold)}</p>
{d.evidence_json.dataset&&<p className="synthetic">Synthetic · {d.evidence_json.dataset}</p>}
<div className="dash-scroll" tabIndex={0}><table><thead><tr><th>Feature</th><th>Observed</th><th>Training mean</th><th>Distance (σ)</th></tr></thead><tbody>{d.evidence_json.deviations.map(f=><tr key={f.feature}><td>{f.feature.replaceAll("_"," ")}</td><td>{fmt(f.actual)}</td><td>{fmt(f.baseline)}</td><td>{f.z===null?"Constant baseline":fmt(f.z)}</td></tr>)}</tbody></table></div>
<p>Investigation suggestion · {hint(d.evidence_json.deviations[0]?.feature)} Deviations are context, not proof of cause.</p>
<div className="dash-controls"><a href={"/logs?application_id="+app}>Open Log Explorer →</a><a href={`/incidents?application_id=${app}&kind=anomaly&ref_id=${d.id}`}>Open incident →</a></div></details>)}
<div className="dash-controls">{before&&<button onClick={()=>set(pages.slice(0,-1))}>Newer detections</button>}{data?.length===30&&<button onClick={()=>set([...pages,data[29].id])}>Older detections</button>}</div>
</section>
}

function Models({user,app,writer}:{user:number;app:string;writer:boolean}){
const client=useQueryClient()
const refresh=()=>client.invalidateQueries({queryKey:["ml",user,app]})
const {data,error,isFetching}=useQuery({queryKey:["ml",user,app,"status"],queryFn:({signal})=>api<Status>("ml/status",app,false,signal),refetchInterval:15000,retry:false})
const train=useMutation({mutationFn:()=>api<Version>("ml/train",app,true),onSettled:refresh})
const history=useQuery({queryKey:["ml",user,app,"history",data?.model?.id],enabled:!!data?.model,queryFn:({signal})=>api<Version[]>("ml/evaluation",app,false,signal),retry:false})
const version=data?.model
const busy=train.isPending||data?.state==="training"
return <>
<section className="dash-panel">
<div className="dash-head"><h2>{version?.evaluation.hybrid?"Hybrid detector":"Isolation Forest"} {version&&"· v"+version.id}</h2><div className="dash-controls">
<button aria-label="Refresh models" disabled={isFetching} onClick={()=>void refresh()}><RefreshCw size={16}/></button>
{writer&&<button aria-pressed="true" disabled={!data?.trainer_available||busy||data.available<data.minimum} onClick={()=>train.mutate()}>{busy?"Training…":version?"Retrain model":"Train model"}</button>}
</div></div>
{error?<p role="alert">{error.message}</p>:!data?<p role="status">Loading model status…</p>:<>
<div className="ml-status"><b>{busy?"Training":data.state.replaceAll("_"," ")}</b><span>{data.available} complete minutes · {data.minimum} required</span></div>
<progress aria-label="Training readiness" max={data.minimum} value={Math.min(data.minimum,data.available)}/>
{!data.trainer_available&&<p role="alert">Run scripts/setup-ml.ps1 to install the CPU trainer.</p>}
{data.error&&<p role="alert">{data.error}</p>}
{train.error&&<p role="alert">{train.error.message}</p>}
{!version&&<p>Collect varied logs across at least 60 nonempty one-minute windows during the last 30 days. Training uses the earliest 80% of selected windows. The remaining 20% are held out for evaluation.</p>}
{version&&<><p>Trained {date(version.created_at)} · {version.scored} newer minutes scored · Last forest score {fmt(version.last_score)}</p>
<p>Processed through the minute starting {date(version.cursor)}. Higher scores mean more unusual behavior. Scores are uncalibrated.</p></>}
<p>Last detector scan · {data.checked_at?date(data.checked_at):"Pending"}</p>
</>}
</section>
{version&&<><section className="dash-panel"><h2>Evaluation</h2><EvaluationPanel ev={version.evaluation} active/></section>
<Timeline user={user} app={app}/>
<section className="dash-panel"><h2>Training history</h2>
{history.error&&<p role="alert">{history.error.message}</p>}
{history.data?.map(v=><details key={v.id}><summary>v{v.id} · {date(v.created_at)} · {v.evaluation.dataset?"Synthetic":"Application data"}</summary><EvaluationPanel ev={v.evaluation}/></details>)}</section></>}
</>
}

export default function MachineLearning({user,writer}:{user:number;writer:boolean}){
const raw=new URLSearchParams(location.search).get("application_id")??""
const [app,choose]=useState(/^[1-9]\d{0,17}$/.test(raw)?raw:"")
return <main className="dash registry ml"><div className="dash-head"><h1>Machine learning</h1>
<div className="dash-controls"><Applications user={user} value={app} change={choose} refresh single/></div></div>
{app?<Models key={app} app={app} user={user} writer={writer}/>:<section className="dash-panel"><h2><BrainCircuit/>Choose an application</h2><p>Train a local CPU model and review changes in traffic, errors, performance and resource usage.</p><a href="/applications">Manage applications →</a></section>}</main>
}
