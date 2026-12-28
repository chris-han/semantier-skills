import {useMemo,useState,useEffect,useRef} from 'react'
import {Button} from '@/components/ui/button'
import {Table,TableBody,TableCell,TableHead,TableHeader,TableRow} from '@/components/ui/table'
import {DecisionView} from '../decision-views/views'
import type {Report,ArgumentLink} from '../decision-views/engine'
import '../decision-views/preview.css'
import {SystemDynamicsMaxGraphCanvas} from '@/screens/ontology-workbench2/system-dynamics-maxgraph-canvas'
import {buildCldLoopLayout,buildSfdLayout} from '@/screens/ontology-workbench2/system-dynamics-projection'
import {SystemDynamicsSimulationControls} from '@/screens/ontology-workbench2/system-dynamics-simulation-controls'
import {semantierDeterministicSystemDynamicsEngine as engine,sd,type SystemDynamicsSimulationSpecV1,type SystemDynamicsSimulationRunV1} from '@/screens/ontology-workbench2/system-dynamics-simulation'
import {canonicalHash} from '@/lib/canonical-json'
import {EChartsComposedChart as Chart} from '@/components/evilcharts/charts/echarts-composed-chart'
import type {SystemDynamicsModelV1} from '@/contracts/system-dynamics-model'
import type {SigmaGraphReadonlySelection} from '@/screens/knowledge-base/graph/sigma-graph-readonly'
import {projects,load,save,type Project,type State,type Observation} from './simulation'

export const decisionProjections=[{value:'argument',label:'论证图'},{value:'alternatives',label:'方案比较'},{value:'causal-loop',label:'因果回路'},{value:'stock-flow',label:'存量流量'},{value:'simulation',label:'情景模拟'}] as const
export type DecisionProjection=typeof decisionProjections[number]['value']
const tr=(zh:string,_en:string)=>zh
export function GeoDecisionBasis({project,s,rows,inspect,inspectSource,inspectGap,decide}:{project:Project;s:State;rows:Observation[];inspect:(r:Observation)=>void;inspectSource:()=>void;inspectGap:()=>void;decide:(choice:string)=>void}){
 const brand=projects[project], bad=rows.find(r=>r.accurate===false), missing=rows.find(r=>r.status!=='complete'), good=rows.find(r=>r.cohort==='品牌'&&r.accurate===true)
 const report:Report=useMemo(()=>{
   const evidence:Report['evidence']=[{id:'position',role:'基准',title:'授权品牌定位',source:brand.version,excerpt:brand.claim}]
   const inputs:ArgumentLink[]=[{from:'position',to:'claim',kind:'condition',label:'对照准则'}]
   if(bad){evidence.push({id:bad.id,role:'偏差观察',title:bad.platform+' · 错误描述',source:bad.id,excerpt:bad.answer});inputs.push({from:bad.id,to:'claim',kind:'rebuts',label:'反驳一致准确'})}
   if(good){evidence.push({id:good.id,role:'反向证据',title:good.platform+' · 准确描述',source:good.id,excerpt:good.answer});inputs.push({from:good.id,to:'claim',kind:'supports',label:'支持局部准确'})}
   if(missing){evidence.push({id:missing.id,role:'证据缺口',title:missing.platform+' · 未能完整核对',source:missing.id,excerpt:missing.answer,missing:true});inputs.push({from:missing.id,to:'claim',kind:'gap',label:'限制判断范围'})}
   return {request:1,subject:'geo',scenario:bad?'deviation':'baseline',revision:brand.version,title:'品牌事实偏差',judgement:bad?'存在局部样本事实偏差，不能推断普遍偏差':'暂无完整样本证实重大偏差；缺失仍为未知',counter:good?.answer??'暂无反向完整材料',reversal:'经独立核对的同口径新证据',candidates:[{value:'argument',label:'论证图'}],evidence,argument:{claim:'当前品牌表述是否一致准确？',inputs,evaluation:{from:'claim',to:'judgement',kind:'assessment',label:'按证据范围判断'}}}
 },[brand,bad?.id,good?.id,missing?.id])
 const show=(id:string)=>{if(id==='position')inspectSource();else{const row=rows.find(r=>r.id===id);if(row)inspect(row);else inspectGap()}}
 if(s.decisionProjection==='argument')return <div data-testid="geo-argument" className="geo-decision-native"><DecisionView report={report} view="argument" t={tr} active={s.selected} inspect={show}/><p className="geo-note">依据版本 {brand.version} · 当前图为模拟 DecisionGraph 投影，不是实际 DLM/规则引擎出具的证明。反证只限制对应命题。</p></div>
 return <section data-testid="geo-options" className="geo-line"><h2>行动方案比较</h2><p className="geo-subtle">相同证据范围 · 不凭空估计内容优化的转化率；选择仅生成内部处置或草稿。</p><Table><TableHeader><TableRow><TableHead>方案</TableHead><TableHead>适用条件 / 约束</TableHead><TableHead>验证所需信息</TableHead><TableHead>行动</TableHead></TableRow></TableHeader><TableBody>{[
  ['继续观察','证据不足，避免不可逆影响','下一轮相同队列','继续观察'],
  ['生成渠道优化方案','事实偏差或发现缺口；渠道证据与权限待确认','原回答与定位版本','生成渠道优化方案'],
  ['独立核对','缺失或相互矛盾的观察','独立有效来源及明确引用','独立核对']
 ].map(([label,condition,needed,choice])=><TableRow key={choice}><TableCell>{label}</TableCell><TableCell>{condition}</TableCell><TableCell>{needed}</TableCell><TableCell><Button size="sm" variant="secondary" onClick={()=>decide(choice)}>选择{label}</Button></TableCell></TableRow>)}</TableBody></Table><p className="geo-note">未调用真实 Decision Engine；候选行动及约束仅为可验收的 typed-projection fixture，外部发布排除。</p></section>
}

const model:SystemDynamicsModelV1={
 schemaVersion:'system-dynamics.v1',modelId:'geo-evidence-feedback-fixture-v1',title:'GEO 证据积累与核查瓶颈',epistemicStage:'E2',
 stocks:[{id:'geo-evidence',label:'可复用证据',symbol:'E',unit:'index',definition:'已核对的证据积累（示意指数）'},{id:'geo-backlog',label:'待核查偏差',symbol:'B',unit:'index',definition:'尚未确认或处理的偏差（示意指数）'}],
 flows:[{id:'evidence-gain',label:'证据形成',from:null,to:'geo-evidence',unit:'index/cycle'},{id:'evidence-decay',label:'证据过期',from:'geo-evidence',to:null,unit:'index/cycle'},{id:'issue-arrival',label:'偏差发现',from:null,to:'geo-backlog',unit:'index/cycle'},{id:'issue-resolution',label:'核查完成',from:'geo-backlog',to:null,unit:'index/cycle'}],
 auxiliaries:[{id:'geo-capability',label:'证据复用效率',definition:'证据形成率的假设增益',unit:'dimensionless'},{id:'geo-throughput',label:'有效核查量',definition:'积压与核查能力约束的处理量',unit:'index/cycle'},{id:'geo-formation',label:'证据形成率',definition:'证据形成流量',unit:'index/cycle'},{id:'geo-demand',label:'核查需求',definition:'积压形成的潜在核查需求',unit:'index/cycle'}],
 causalLinks:[{id:'e-to-c',from:'geo-evidence',to:'geo-capability',polarity:'positive'},{id:'c-to-f',from:'geo-capability',to:'geo-formation',polarity:'positive'},{id:'f-to-e',from:'geo-formation',to:'geo-evidence',polarity:'positive'},{id:'b-to-d',from:'geo-backlog',to:'geo-demand',polarity:'positive'},{id:'d-to-t',from:'geo-demand',to:'geo-throughput',polarity:'positive'},{id:'t-to-b',from:'geo-throughput',to:'geo-backlog',polarity:'negative',label:'减少积压'}],
 loops:[{id:'R1',label:'证据复用飞轮',kind:'reinforcing',linkIds:['e-to-c','c-to-f','f-to-e'],description:'证据形成与复用的假设自增强机制'},{id:'B1',label:'偏差核查平衡',kind:'balancing',linkIds:['b-to-d','d-to-t','t-to-b'],description:'核查量受容量限制，降低待核查偏差'}],delays:[]
}
const params={base:{value:2,unit:'index/cycle',provenance:'合成假设'},gain:{value:0.04,provenance:'合成假设'},decay:{value:0.08,unit:'1/cycle',provenance:'合成假设'},arrival:{value:3,unit:'index/cycle',provenance:'合成假设'},capacity:{value:2,range:[1,5] as [number,number],unit:'index/cycle',provenance:'合成假设'},rate:{value:0.5,unit:'1/cycle',provenance:'合成假设'}}
const specBase:SystemDynamicsSimulationSpecV1={
 schemaVersion:'system-dynamics-simulation.v1',specId:'geo-evidence-feedback-hypothesis-v1',modelId:model.modelId,modelHash:'',decisionQuestion:'增加独立核查容量是否减少积压？',horizonNote:'12 合成周期，RK4，dt=0.25',claimBoundary:'合成参数的结构性情景计算；不预测曝光、流量或因果效果。',
 time:{unit:'cycle',start:0,stop:12,dt:.25,method:'rk4'},stocks:{'geo-evidence':{initialValue:6,unit:'index',nonNegative:true},'geo-backlog':{initialValue:5,unit:'index',nonNegative:true}},parameters:params,
 auxiliaries:{'geo-capability':sd.min(sd.c(2),sd.add(sd.c(1),sd.mul(sd.ref('gain'),sd.ref('geo-evidence')))),'geo-formation':sd.mul(sd.ref('base'),sd.ref('geo-capability')),'geo-demand':sd.mul(sd.ref('rate'),sd.ref('geo-backlog')),'geo-throughput':sd.min(sd.ref('capacity'),sd.ref('geo-demand'))},
 flowEquations:{'evidence-gain':sd.ref('geo-formation'),'evidence-decay':sd.mul(sd.ref('decay'),sd.ref('geo-evidence')),'issue-arrival':sd.ref('arrival'),'issue-resolution':sd.ref('geo-throughput')},
 scenarios:[{id:'baseline',label:'维持现状',description:'核查容量 2 指数/周期',parameterOverrides:{}},{id:'independent-check',label:'增加独立核查容量',description:'核查容量 4 指数/周期',parameterOverrides:{capacity:4}},{id:'capacity-loss',label:'核查容量不足',description:'核查容量 1 指数/周期',parameterOverrides:{capacity:1}}],
 excludedMechanisms:['真实 AI 平台排序、引用变化、用户流量、内容发布'],
 quantityBasis:{kind:'normalized-index',version:'1',arithmetic:'dimensionless-coordinates',coordinates:Object.fromEntries([...model.stocks,...model.flows,...model.auxiliaries,...Object.entries(params).map(([id,param])=>({id,unit:('unit' in param?param.unit:'dimensionless')})),{id:'time',unit:'cycle'}].map(item=>[item.id,{unit:item.unit??'dimensionless',referenceValue:1}]))}
}
// The original layout builders encode an intelligence-economy example. Reuse their
// typed IR and maxGraph renderer, not their domain-specific placement/regions.
const cld=buildCldLoopLayout(model),sfd=buildSfdLayout(model)
const cldXY:Record<string,[number,number]>={'geo-evidence':[165,75],'geo-capability':[78,190],'geo-formation':[252,190],'geo-backlog':[485,75],'geo-demand':[398,190],'geo-throughput':[572,190]}
Object.assign(cld,{width:650,height:272,regions:[{id:'learning-value',label:'R1 · 证据复用飞轮',x:12,y:14,width:310,height:233},{id:'qualification-constraint',label:'B1 · 偏差核查平衡',x:332,y:14,width:310,height:233}],nodes:cld.nodes.map(n=>({...n,region:n.id==='geo-backlog'||n.id==='geo-demand'||n.id==='geo-throughput'?'qualification-constraint':'learning-value',anchor:true,x:cldXY[n.id][0],y:cldXY[n.id][1]}))})
Object.assign(sfd,{width:650,height:280,regions:[{id:'learning-value',label:'证据积累',x:12,y:10,width:626,height:124},{id:'qualification-constraint',label:'偏差核查',x:12,y:147,width:626,height:124}],stocks:sfd.stocks.map((n,i)=>({...n,x:325,y:76+137*i,region:i===0?'learning-value':'qualification-constraint'})),boundaries:sfd.boundaries.map(b=>({...b,x:b.role==='source'?65:585,y:b.flowId.startsWith('evidence')?76:213})),flows:sfd.flows.map(f=>{const y=f.id.startsWith('evidence')?76:213;const x=f.from?470:180;return {...f,valve:{x,y},labelAnchor:{x,y:y-14},points:[{x:f.from?384:87,y},{x:f.from?563:266,y}]}})})
type CachedDynamics={run:SystemDynamicsSimulationRunV1;baseline:SystemDynamicsSimulationRunV1}
const cacheKey=(project:Project,scenario:string)=>'geo-dynamics-v2:'+project+':'+scenario
export function GeoDynamics({project,s,change,inspect}:{project:Project;s:State;change:(p:Partial<State>)=>void;inspect:(text:string)=>void}){
 const [spec,setSpec]=useState<SystemDynamicsSimulationSpecV1|null>(null),[run,setRun]=useState<SystemDynamicsSimulationRunV1|null>(()=>load<CachedDynamics|null>(cacheKey(project,s.sdScenario),null)?.run??null),[baseline,setBaseline]=useState<SystemDynamicsSimulationRunV1|null>(()=>load<CachedDynamics|null>(cacheKey(project,s.sdScenario),null)?.baseline??null),[error,setError]=useState(''),[playing,setPlaying]=useState(false)
 const generation=useRef(0)
 useEffect(()=>{let alive=true;canonicalHash(model).then(h=>{if(alive)setSpec({...specBase,modelHash:'sha256:'+h})});return()=>{alive=false;generation.current++}},[])
 const scenario=s.sdScenario,frame=s.sdFrame
 const qualification=spec?engine.qualify(model,spec):null
 useEffect(()=>{if(!playing||!run)return;const timer=window.setInterval(()=>{const next=Math.min(frame+1,run.time.length-1);change({sdFrame:next});if(next===run.time.length-1)setPlaying(false)},140);return()=>clearInterval(timer)},[playing,run,frame,change])
 const calculate=async()=>{if(!spec)return;const seq=++generation.current;setPlaying(false);setError('');try{const [r,b]=await Promise.all([engine.run(model,spec,scenario),engine.run(model,spec,'baseline')]);if(seq!==generation.current)return;setRun(r);setBaseline(b);save(cacheKey(project,scenario),{run:r,baseline:b});change({sdFrame:0});}catch(e){if(seq===generation.current)setError(String(e))}}
 const selection:SigmaGraphReadonlySelection=s.sdSelection?{type:s.sdSelection.startsWith('edge:')?'edge':'node',id:s.sdSelection.replace(/^edge:|^node:/,'')}:null
 const select=(x:SigmaGraphReadonlySelection)=>{change({sdSelection:x?x.type+':'+x.id:''});if(x){const obj=[...model.stocks,...model.auxiliaries,...model.flows,...model.causalLinks].find(m=>m.id===x.id);inspect(obj?JSON.stringify(obj,null,2):x.id)}}
 const simulation=s.decisionProjection==='simulation'
 const points=run&&baseline?run.time.map((t,i)=>({t,baseline:baseline.stocks['geo-backlog'].values[i],scenario:run.stocks['geo-backlog'].values[i]})):[]
 return <section data-testid="geo-dynamics">
   <p className="geo-note">假设模型 · 证据复用飞轮 R1 与核查积压平衡 B1。结构和数值均未以真实 GEO 数据校准。</p>
   <div className="geo-model-canvas"><SystemDynamicsMaxGraphCanvas projection={s.decisionProjection==='stock-flow'?'stock-flow':'causal-loop'} sfd={sfd} cld={cld} run={simulation?run:null} baselineRun={simulation?baseline:null} frameIndex={frame} insights={null} selection={selection} onSelect={select}/></div>
   {simulation&&<><h2>核查容量情景推演</h2><p>12 周期 · RK4 · 初始证据指数 6、积压指数 5、偏差到达 3/周期。仅计算假设条件；不改变真实排程或对外动作。</p><SystemDynamicsSimulationControls spec={spec} qualification={qualification} scenarioId={scenario} run={run} frameIndex={frame} playing={playing} onScenarioChange={id=>{generation.current++;const cached=load<CachedDynamics|null>(cacheKey(project,id),null);setRun(cached?.run??null);setBaseline(cached?.baseline??null);setPlaying(false);change({sdScenario:id,sdFrame:0})}} onRun={calculate} onTogglePlay={()=>{if(run&&frame>=run.time.length-1)change({sdFrame:0});setPlaying(!playing)}} onReset={()=>{setPlaying(false);change({sdFrame:0})}} onFrameChange={value=>{setPlaying(false);change({sdFrame:value})}}/>{error&&<p role="alert">{error}</p>}{points.length>0&&<><h2>待核查偏差指数 · 基准与情景</h2><Chart data={points} renderer="svg" animation={false} config={{baseline:{label:'维持现状',colors:{light:['var(--asimov-muted)'],dark:['var(--asimov-muted)']}},scenario:{label:'当前情景',colors:{light:['var(--asimov-visualization-swatch-deep)'],dark:['var(--asimov-visualization-swatch-deep)']}}}} className="h-[200px] w-full" xDataKey="t"><Chart.Grid/><Chart.XAxis dataKey="t"/><Chart.YAxis/><Chart.Line dataKey="baseline"/><Chart.Line dataKey="scenario"/></Chart><p data-testid="geo-sd-result">期末基准 {points.at(-1)!.baseline.toFixed(2)} · 当前情景 {points.at(-1)!.scenario.toFixed(2)}（合成指数）</p><p className="geo-note">本地复用真实确定性数值引擎 {run!.engine.id} v{run!.engine.version}，不是 State Evolution 的签名、封存业务运行。</p></>}</>}
 </section>
}
