import {useMemo,useEffect,useRef,useState} from 'react'
import {Button} from '@/components/ui/button'
import {AsimovSelect} from '@/components/ui/asimov-select'
import {Table,TableBody,TableCell,TableHead,TableHeader,TableRow} from '@/components/ui/table'
import {monitoringTable} from '@/screens/operations-workbench/monitoring-table'
import {WorkflowSimulationControls} from '@/screens/workflows/workflow-simulation-controls'
import {buildBpmnJsXml} from '@/lib/bpmn-js-canvas-xml'
import {canonicalHash} from '@/lib/canonical-json'
import type {WorkflowDefinitionIR,WorkflowCollaborationDefinition,WorkflowEdgeDefinition} from '@/contracts/workflow-runtime'
import type {WorkflowExecutionSimulationState} from '@/contracts/workflow-execution-simulation'
import Viewer from 'bpmn-js/lib/Viewer'
import 'bpmn-js/dist/assets/diagram-js.css'
import 'bpmn-js/dist/assets/bpmn-js.css'
import 'bpmn-js/dist/assets/bpmn-font/css/bpmn.css'
import {schedule,runs,service,workspace,type State,type Project} from './simulation'

export const executionProjections=[{value:'workflow',label:'工作流'},{value:'tasks',label:'任务'},{value:'schedules',label:'排程'},{value:'history',label:'执行历史'}] as const
export type ExecutionProjection=typeof executionProjections[number]['value']
const nodes=[
 {id:'start',kind:'observe',label:'意图 / 触发',responsibilityRef:'agent',config:{bpmnElementKind:'start_event'}},
 {id:'cohort',kind:'compute',label:'确定采样范围',responsibilityRef:'agent'},
 {id:'collect',kind:'observe',label:'采集回答与引用',responsibilityRef:'agent'},
 {id:'compare',kind:'compute',label:'核对证据与定位',responsibilityRef:'decision'},
 {id:'gate',kind:'decide',label:'重大偏差 / 未知？',responsibilityRef:'decision'},
 {id:'quiet',kind:'compute',label:'记录并继续监测',responsibilityRef:'decision'},
 {id:'review',kind:'compute',label:'评估行动与缺口',responsibilityRef:'decision'},
 {id:'report',kind:'compute',label:'形成可检查报告',responsibilityRef:'decision'},
 {id:'end',kind:'terminal',label:'本轮完成',responsibilityRef:'decision'},
] as const
const edge=(from:string,to:string,conditionRef?:string):WorkflowEdgeDefinition=>({dependency:{dependencyClass:'completion'},id:from+'-'+to,source:from,target:to,transitionClass:conditionRef?'conditional' as const:'normal' as const,...(conditionRef?{conditionRef}:{})})
const definition:WorkflowDefinitionIR={schemaVersion:'workflow_definition.v1',workflowId:'geo-observation-fixture',workflowVersion:'1',ownerRef:'mock:geo',topology:'dag',
 responsibilityTopology:{participants:[{id:'semantier',label:'GEO',controlBoundary:'internal'}],partitions:[{id:'agent',participantRef:'semantier',label:'执行 / 采集',actorKind:'agent_role'},{id:'decision',participantRef:'semantier',label:'分析 / 决策',actorKind:'agent_role'}]},
 nodes:[...nodes],edges:[edge('start','cohort'),edge('cohort','collect'),edge('collect','compare'),edge('compare','gate'),edge('gate','quiet','no-material-change'),edge('gate','review','material-or-unknown'),edge('quiet','report'),edge('review','report'),edge('report','end')]
}
const collaboration:WorkflowCollaborationDefinition={schemaVersion:'workflow_collaboration.v1',collaborationId:'geo-observation-collaboration',collaborationVersion:'1',workflowId:definition.workflowId,workflowVersion:definition.workflowVersion,messageFlows:[]}
const bounds=(x:number,y:number,width=130,height=62)=>({x,y,width,height})
const diagram=buildBpmnJsXml(definition,collaboration,{schemaVersion:'workflow_bpmn_layout.v1',channels:{},workflowRef:definition.workflowId,participantBounds:{semantier:bounds(10,10,1070,400)},laneBounds:{agent:bounds(40,10,1040,155),decision:bounds(40,165,1040,245)},nodeBounds:{
 start:bounds(95,67,36,36),cohort:bounds(182,54),collect:bounds(365,54),compare:bounds(365,235),gate:bounds(545,241,50,50),quiet:bounds(650,188),review:bounds(650,318),report:bounds(825,253),end:bounds(1010,266,36,36)
},edgeRoutes:{},messageRoutes:{}})
const nodeLabel=(id:string)=>nodes.find(n=>n.id===id)?.label??id
const observedPath=['start','cohort','collect','compare','gate','quiet','report','end']
function tracePath(scenario:string){return ['start','cohort','collect','compare','gate',scenario==='normal'?'quiet':'review','report','end']}
function nodeInfo(id:string){return ({start:'本次工作目标或已明确的排程触发。',cohort:'绑定项目、问题队列、定位参考版本与授权范围。',collect:'Hermes Browser Tool 与平台适配器；实际运行时保留每条回答和引用回执。',compare:'知识形成与证据核查；未知不能当作未曝光。',gate:'真实模式需要 DecisionGraph / 决策引擎证据；Mock 仅为条件分支展示。',quiet:'常规记录、不打扰用户；等待下一次授权触发。',review:'比较行动候选、约束、反证与信息缺口。',report:'报告与观察版本的只读检查。',end:'完成本轮，不代表长期监控结束。'} as Record<string,string>)[id]??''}

export function GeoWorkflow({s,project,change,inspect,openDecision}:{s:State;project:Project;change:(x:Partial<State>)=>void;inspect:(text:string)=>void;openDecision:()=>void}){
 const host=useRef<HTMLDivElement>(null),viewer=useRef<any>(null),[ready,setReady]=useState(false),[failure,setFailure]=useState(''),[hash,setHash]=useState(''),[playing,setPlaying]=useState(false),[speed,setSpeed]=useState(1)
 const onSelect=useRef(inspect);onSelect.current=inspect
 const replay=s.flowMode==='simulate',path=replay?tracePath(s.flowScenario):observedPath
 const step=replay?s.flowStep:s.phase==='review'||s.phase==='accepted'?path.length-1:s.phase==='running'?2:s.phase==='planned'?1:0
 useEffect(()=>{let alive=true;canonicalHash(definition).then(h=>{if(alive)setHash('sha256:'+h)});return()=>{alive=false}},[])
 useEffect(()=>{
  const root=host.current;if(!root)return
  const v=new Viewer({container:root});viewer.current=v;let alive=true
  const fit=()=>{if(alive)try{v.get<{zoom(mode:'fit-viewport'):void}>('canvas').zoom('fit-viewport')}catch{}}
  v.importXML(diagram).then(()=>{if(!alive)return;setReady(true);fit();v.on('element.click',(e:{element:{id:string}})=>{const id=e.element.id;if(nodes.some(n=>n.id===id))onSelect.current(nodeLabel(id)+'\n'+nodeInfo(id))})}).catch((e:any)=>{if(alive)setFailure(String(e))})
  const resize=new ResizeObserver(fit);resize.observe(root)
  return()=>{alive=false;resize.disconnect();v.destroy();viewer.current=null}
 },[])
 useEffect(()=>{if(!ready||!viewer.current)return;const c=viewer.current.get('canvas');for(const n of nodes){c.removeMarker(n.id,'geo-bpmn-complete');c.removeMarker(n.id,'geo-bpmn-current');if(path.indexOf(n.id)>=0&&path.indexOf(n.id)<step)c.addMarker(n.id,'geo-bpmn-complete');if(path[step]===n.id)c.addMarker(n.id,'geo-bpmn-current')}},[ready,step,replay,s.flowScenario])
 useEffect(()=>{if(!playing||!replay)return;if(step>=path.length-1){setPlaying(false);return}const timer=window.setTimeout(()=>change({flowStep:step+1}),850/speed);return()=>clearTimeout(timer)},[playing,step,speed,replay,change])
 const state:WorkflowExecutionSimulationState|null=hash?{schemaVersion:'workflow_execution_simulation_state.v1',mode:replay?'simulated':'observed',simulationRef:'mock:'+project+':'+(replay?s.flowScenario:'observed'),definitionRef:'mock:geo-observation-fixture',definitionHash:hash,workflowId:definition.workflowId,workflowVersion:definition.workflowVersion,instanceRef:replay?null:'mock:'+project, status:step===path.length-1?'completed':replay?'running':s.phase==='running'?'running':'idle',observedAt:'2026-12-23T13:00:00Z',clock:{step,elapsedMs:null},nodeStates:Object.fromEntries(nodes.map(n=>[n.id,{status:path.indexOf(n.id)<0?'skipped':path.indexOf(n.id)<step?'completed':path.indexOf(n.id)===step?'running':'not_reached'}])),edgeStates:Object.fromEntries(definition.edges.map(e=>[e.id,{active:false,traversed:path.slice(0,step+1).includes(e.source)&&path.slice(0,step+1).includes(e.target)}])),activeEdgeIds:[],waits:[],retries:[],effects:[],checkpoints:[],interactions:[],trajectoryRef:null,scenarioRef:replay?s.flowScenario:null,...(replay?{replay:{traceRef:'mock:scenario:'+s.flowScenario,currentStep:step,totalSteps:path.length,boundary:null}}:{})}:null
 return <section data-testid="geo-workflow">
  <div className="geo-row"><AsimovSelect aria-label="流程模式" value={s.flowMode} options={[{value:'observed',label:'当前执行（模拟记录）'},{value:'simulate',label:'情景推演'}]} onValueChange={v=>{setPlaying(false);change({flowMode:v as State['flowMode']})}}/>{replay&&<AsimovSelect aria-label="工作流情景" value={s.flowScenario} options={[{value:'normal',label:'常规无变化'},{value:'exception',label:'重大偏差'},{value:'missing',label:'授权过期 / 未知'}]} onValueChange={v=>{setPlaying(false);change({flowScenario:v,flowStep:0})}}/>}</div>
  <p className="geo-note">{replay?'这是可回放的假设分支，不派发任务、不改变实际状态或周期回执。':'展示当前 GEO Mock 责任的执行位置，不是签名执行轨迹。'}</p>
  <div className="asimov-bpmn-stage geo-bpmn"><div ref={host} className="asimov-bpmn-canvas-host geo-bpmn-host"/></div>{failure&&<p role="alert">{failure}</p>}
  <div className="geo-row"><strong>{nodeLabel(path[step]??'start')}</strong><span className="geo-subtle">{step+1}/{path.length} · {replay?'情景步骤':'当前模拟进度'}</span><Button variant="secondary" size="sm" onClick={()=>inspect(nodeLabel(path[step])+'\n'+nodeInfo(path[step]))}>检查此步骤</Button><Button size="sm" variant="secondary" onClick={openDecision}>查看关联决策</Button></div>
  {replay&&<WorkflowSimulationControls active paused={!playing} speed={speed} state={state} onToggle={()=>{setPlaying(false);change({flowMode:'observed'})}} onPlayPause={()=>{if(step===path.length-1)change({flowStep:0});setPlaying(!playing)}} onReset={()=>{setPlaying(false);change({flowStep:0})}} onSpeedChange={setSpeed} onSeek={v=>{setPlaying(false);change({flowStep:v})}}/>}
  <p className="geo-note">复用正式 BPMN XML 投影、bpmn-js 渲染器及 WorkflowSimulationControls；场景轨迹由本 Mock 提供。真实 State Evolution / Decision Engine 接入待验收之后。</p>
 </section>
}

export function ScopedOperations({project,s,change,navigate,inspect,create,toggle}:{project:Project;s:State;change:(p:Partial<State>)=>void;navigate:(p:string)=>void;inspect:(text:string)=>void;create:()=>void;toggle:()=>void}){
 const series=schedule(project),snapshot=service.snapshot(workspace)
 const tasks=series?snapshot.tasks.filter(t=>t.scheduleId===series.id):[],attempts=series?runs(project):[]
 const view=s.executionProjection,sort=s.opsSort
 const rows=view==='tasks'?tasks.map(t=>({id:t.id,label:t.title,status:t.status,time:t.dueAt??'—',detail:'revision '+t.revision})):view==='schedules'?(series?[{id:series.id,label:series.title,status:series.status,time:series.nextTriggerAt??'—',detail:(series.series?.completed??0)+' / 2 · 300s'}]:[]):attempts.map(r=>({id:r.id,label:r.occurrenceId,status:r.status,time:r.triggeredAt??'—',detail:r.resultEvidenceRef??'未形成回执'}))
 const table=monitoringTable<(typeof rows)[number]>(rows,[['label','对象',r=>r.label],['status','状态',r=>r.status],['time',view==='schedules'?'下次触发 (UTC)':'时间 (UTC)',r=>r.time],['detail','版本 / 回执',r=>r.detail]],'sort',sort,p=>change({opsSort:p.sort??''}))
 const openGlobal=()=>{const q=new URLSearchParams({destination:view==='history'?'execution-history':view==='schedules'?'schedules':'tasks'});if(series){if(view==='history'){q.set('run-series',series.id);if(attempts.some(r=>r.id===s.opsSelection))q.set('run-id',s.opsSelection)}else if(view==='schedules'){q.set('schedule-id',series.id);q.set('schedule-q',series.title)}else q.set('q',series.title)}navigate('/operations-preview?'+q)}
 return <section data-testid="geo-context-operations"><div className="geo-split"><div><h2>{view==='tasks'?'当前责任的任务':view==='schedules'?'当前责任的排程':'当前责任的执行历史'}</h2><p className="geo-note">项目 {project} · 精确 GEO 系列范围；同一 Operations mock service，非独立任务账本。</p></div><div className="geo-row"><Button size="sm" variant="secondary" disabled={!series} onClick={openGlobal}>在全局运营中查看所选范围</Button>{!series?<Button size="sm" variant="secondary" onClick={create}>创建周期任务</Button>:view==='schedules'&&<Button size="sm" variant="secondary" disabled={series.status==='disabled'} onClick={toggle}>{series.status==='paused'?'恢复':'暂停'}</Button>}</div></div>
 {table.rows.length?<div className="geo-table-wrap"><Table><TableHeader><TableRow>{table.headers}</TableRow></TableHeader><TableBody>{table.rows.map(r=><TableRow key={r.id} data-state={r.id===s.opsSelection?'selected':undefined} onClick={()=>{change({opsSelection:r.id});inspect(r.label+'\n'+r.id+'\n'+r.status+'\n'+r.time+'\n'+r.detail)}}><TableCell><button className="text-left" onClick={()=>{change({opsSelection:r.id});inspect(r.label+'\n'+r.id+'\n'+r.status+'\n'+r.time+'\n'+r.detail)}}>{r.label}</button></TableCell><TableCell>{({enabled:'已启用',paused:'已暂停',disabled:'已完成 / 关闭',ready:'可继续',waiting:'等待中',running:'运行中',accepted:'已验收',failed:'失败',blocked:'受阻'} as Record<string,string>)[r.status]??r.status}</TableCell><TableCell>{r.time}</TableCell><TableCell className="font-mono text-xs">{r.detail}</TableCell></TableRow>)}</TableBody></Table></div>:<p className="geo-note">当前 GEO 责任尚无{view==='history'?'执行回执':view==='schedules'?'排程':'任务'}。不会显示其他项目的运营记录。</p>}
 </section>
}
