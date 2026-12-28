import * as native from '@/screens/operations-workbench/operations-preview-fixture'

export const workspace = native.previewWorkspaceChoices[0].id
export const platforms = ['豆包','腾讯元宝','DeepSeek','千问','Kimi'] as const
export const projects = { A: { brand:'澄川', source:'品牌定位.md', version:'A-v2', digest:'mock:brand-a-v2', claim:'企业知识检索与证据追溯；不提供自动合规认证' }, B: { brand:'星岭', source:'品牌定位.md', version:'B-v1', digest:'mock:brand-b-v1', claim:'供应链协作；不提供自动合规认证' } } as const
export type Project = keyof typeof projects
export type Phase = 'new'|'planned'|'running'|'review'|'accepted'
export type View = 'dashboard'|'flow'|'decision'
export type ChatTurn = {role:'user'|'assistant';text:string;ref?:string}
export type RightPane = 'chat'|'inspector'|'closed'
export type Observation = { id:string; platform:string; cohort:'品牌'|'需求'; cycle:number; status:'complete'|'partial'|'unavailable'|'expired'|'uncertain'; mention:boolean|null; accurate:boolean|null; answer:string; citation:'inline'|'listed'|'not_exposed'|'unknown' }
export type State = { phase:Phase; view:View; intent:string; source:boolean; assumption:string; choice:string; references:string[]; documentPath:string; citationId:string; sourcePath:string; sourceParagraph:number; filter:string; selected:string; recovered:boolean; inspect:boolean; chatDraft:string; chatTurns:ChatTurn[]; rightPane:RightPane; inspectText:string; query:string; executionProjection:'workflow'|'tasks'|'schedules'|'history'; flowMode:'observed'|'simulate'; flowScenario:string; flowStep:number; decisionProjection:'argument'|'alternatives'|'causal-loop'|'stock-flow'|'simulation'; sdScenario:string; sdFrame:number; sdSelection:string; opsSelection:string; opsSort:string }
export const defaults:State = {phase:'new',view:'dashboard',intent:'',source:false,assumption:'中国五个主流 AI 网页端；品牌与需求问题分开',choice:'',references:[],documentPath:'',citationId:'',sourcePath:'',sourceParagraph:0,filter:'全部',selected:'',recovered:false,inspect:false,chatDraft:'',chatTurns:[],rightPane:'chat',inspectText:'',query:'',executionProjection:'workflow',flowMode:'observed',flowScenario:'normal',flowStep:0,decisionProjection:'argument',sdScenario:'baseline',sdFrame:0,sdSelection:'',opsSelection:'',opsSort:''}
const key='geo-journey-mock-v1:'
export function load<T>(id:string, fallback:T):T { try { return JSON.parse(localStorage.getItem(key+id)||'null')??fallback } catch {return fallback} }
export function save<T>(id:string,value:T){localStorage.setItem(key+id,JSON.stringify(value))}
export function projectState(p:Project){const state={...defaults,...load<Partial<State>>('state-'+p,{})};if(!['dashboard','flow','decision'].includes(state.view))state.view='dashboard';return state}
export function observations(p:Project, cycle:number, recovered=false):Observation[] {
  const b=projects[p].brand
  return platforms.flatMap((platform,i)=> (['品牌','需求'] as const).map(cohort=>{
    const id=p+'-'+cycle+'-'+i+'-'+cohort
    const status:Observation['status']= cycle===2 && i===0 && cohort==='品牌'&&!recovered?'expired':i===4&&cohort==='需求'?'unavailable':i===3&&cohort==='需求'?'partial':cycle===1&&i===1&&cohort==='需求'?'uncertain':'complete'
    const material=cycle>=2&&i===0&&cohort==='品牌'&&recovered
    const mention=status==='complete'?(cohort==='品牌'||i%2===0):null
    const accurate=status==='complete'&&cohort==='品牌'?!material:null
    const citation=status==='complete'?(i===1?'listed':i===2?'not_exposed':'inline'):'unknown'
    const answer=status==='expired'?'模拟登录过期；未观察到回答。':status==='unavailable'?'模拟平台不可用；不得记作未曝光。':status==='partial'?'模拟回答不完整；暂不计入可比样本。':status==='uncertain'?'模拟提交确认不明；先核对，不重复发送。':material?b+'提供自动合规认证。':mention?b+'提供'+(p==='A'?'企业知识检索与证据追溯。':'供应链协作。'):'样本回答列举了其他方案，未提到'+b+'。'
    return {id,platform,cohort,cycle,status,mention,accurate,answer,citation}
  }))
}
export const service=native.createOperationsPreviewService()
const scheduleTitle=(p:Project)=>'GEO · '+p+' · '+projects[p].brand+' · 豆包 5 分钟 × 2'
export function schedule(p:Project){return service.snapshot(workspace).schedules.find(x=>x.title===scheduleTitle(p))}
export function runs(p:Project){const s=schedule(p);return service.snapshot(workspace).executions.filter(x=>x.scheduleId===s?.id)}
type Checkpoint={ count:number; paused:boolean; first:string }
const first='2026-12-23T13:00:00Z'
function checkpoint(p:Project){const s=schedule(p); if(s)save<Checkpoint>('ops-'+p,{count:s.series?.completed??0,paused:s.status==='paused',first})}
export function ensureSchedule(p:Project){if(!schedule(p))service.createFiniteSeries(workspace,scheduleTitle(p),first,300,2); checkpoint(p);return schedule(p)!}
export function advance(p:Project){const s=schedule(p);if(s?.status==='enabled'&&s.nextOccurrenceId){service.simulateNextOccurrence(workspace,s.id,s.revision);checkpoint(p)}}
export function toggle(p:Project){const s=schedule(p);if(s&&s.status!=='disabled'){service.changeSchedule(workspace,s.id,s.revision,s.status==='paused'?'resume':'pause');checkpoint(p)}}
for(const p of ['A','B'] as const){const c=load<Checkpoint|null>('ops-'+p,null);if(c){ensureSchedule(p);for(let i=0;i<c.count;i++)advance(p);if(c.paused)toggle(p)}}
service.observeCockpit(()=>{for(const p of ['A','B'] as const)checkpoint(p)})
// No OS task runs while the preview is closed. Reopen applies exactly two virtual clock ticks.
const deferred=load<Project|null>('virtual-reopen',null)
if(deferred){save('virtual-reopen',null);advance(deferred);advance(deferred)}
export const offlineOperations=async()=>({...native,createOperationsPreviewService:()=>service})

