import { useEffect,useState,useSyncExternalStore } from 'react'
import { Button } from '@/components/ui/button'
import { AsimovSelect } from '@/components/ui/asimov-select'
import { AsimovCenterRailFooter,AsimovCenterRailSelect,AsimovCenterRailDivider,AsimovCenterRailText } from '@/components/asimov/asimov-center-rail-footer'
import { PreviewRail } from '../shared/sidebar'
import { PreviewInspector,openPreviewPane } from '../shared/inspector'
import { ContextChatPane,ContextChat,openContextChat } from './context-chat'
import {GeoWorkflow,ScopedOperations,executionProjections,type ExecutionProjection} from './execution-projection'
import {CaseFiles,CaseDocumentCanvas,CitationInspector} from './case-document-ui'
import {caseDocs,getDoc,latestDoc,makeReport,makeResponse,reviseResponse,markAccepted,type CitationSource} from './case-documents'
import {GeoDecisionBasis,GeoDynamics,decisionProjections,type DecisionProjection} from './decision-projection'
import { projects,platforms,projectState,save,load,observations,service,schedule,runs,ensureSchedule,advance,toggle,type Project,type State,type View,type Observation } from './simulation'

const views=[{value:'dashboard',label:'SOP Dashboard'},{value:'flow',label:'执行过程'},{value:'decision',label:'决策'}]
const statusLabel={complete:'完整',partial:'部分',unavailable:'不可用',expired:'登录过期',uncertain:'提交不明'}
const citeLabel={inline:'正文引用',listed:'仅来源列表',not_exposed:'未暴露引用',unknown:'未知'}
const B=({children,onClick,disabled=false}:{children:React.ReactNode;onClick:()=>void;disabled?:boolean})=><Button size="sm" variant="secondary" disabled={disabled} onClick={onClick}>{children}</Button>
const Stat=({label,value,detail}:{label:string;value:string;detail:string})=><div className="geo-stat"><span className="geo-subtle">{label}</span><strong>{value}</strong><span className="geo-subtle">{detail}</span></div>
export function GeoJourney({navigate}:{navigate:(href:string)=>void}){
  const [project,setProject]=useState<Project>(()=>load('current-project','A'))
  const [s,setS]=useState<State>(()=>projectState(project))
  const [edit,setEdit]=useState(false)
  const query=s.query,inspectText=s.inspectText
  const [,refresh]=useState(0)
  useSyncExternalStore(service.observeCockpit,service.cockpitVersion)
  useEffect(()=>{const id=window.setInterval(()=>refresh(v=>v+1),1200);return()=>clearInterval(id)},[])
  useEffect(()=>{save('state-'+project,s)},[project,s])
  const data=projects[project], task=schedule(project), execution=runs(project), completed=task?.series?.completed??0
  const cycle=completed>=2?2:completed===1?1:0
  const rows=s.phase==='review'||s.phase==='accepted'?observations(project,cycle,s.recovered):[]
  const filtered=rows.filter(r=>s.filter==='全部'||r.platform===s.filter)
  const current=rows.find(r=>r.id===s.selected)||rows.find(r=>r.platform==='豆包'&&r.cohort==='品牌')
  const expired=rows.find(r=>r.status==='expired')
  const deviation=rows.find(r=>r.accurate===false)
  const complete=rows.filter(r=>r.status==='complete')
  const branded=complete.filter(r=>r.cohort==='品牌'), need=complete.filter(r=>r.cohort==='需求')
  const discovery=need.filter(r=>r.mention).length, accuracy=branded.filter(r=>r.accurate).length
  const change=(values:Partial<State>)=>setS(v=>{const next={...v,...values};save('state-'+project,next);return next})
  const setQuery=(query:string)=>change({query})
  const setInspectText=(inspectText:string)=>change({inspectText})
  const selectProject=(p:Project)=>{save('state-'+project,s);save('current-project',p);setProject(p);setS(projectState(p));setEdit(false)}
  const documents=caseDocs(project),doc=getDoc(project,s.documentPath),source=getDoc(project,s.sourcePath)
  const view=(v:View)=>change({view:v,documentPath:'',sourcePath:'',inspectText:s.inspectText==='citation'?'files':s.inspectText})
  const openFiles=()=>{setInspectText('files');openPreviewPane('inspector')}
  const openDocument=(path:string)=>{const d=getDoc(project,path);if(!d)return;change({documentPath:d.path,sourcePath:'',citationId:d.citations[0]?.id??'',inspectText:'citation'});openPreviewPane('inspector')}
  const selectCitation=(id:string)=>{change({citationId:id,sourcePath:'',inspectText:'citation'});openPreviewPane('inspector')}
  const openCitationSource=(ref:CitationSource)=>{const d=getDoc(project,ref.path);if(d?.hash!==ref.hash)return;change({sourcePath:ref.path,sourceParagraph:ref.paragraph,inspectText:'citation'});openPreviewPane('inspector')}
  const referenceDocument=(path:string)=>{const d=getDoc(project,path);if(!d?.accepted||s.references.includes(path))return;change({references:[...s.references,path]})}
  const closeDocument=()=>{change({documentPath:'',sourcePath:'',inspectText:'files'});openPreviewPane('inspector')}
  const acceptDocument=()=>{if(doc&&markAccepted(project,doc.path)){change({phase:'accepted'});refresh(v=>v+1)}}
  const reviseDocument=()=>{if(doc){const revised=reviseResponse(project,doc);openDocument(revised.path)}}
  const createResearchReport=()=>{const d=makeReport(project,rows,true);if(d)openDocument(d.path)}
  const inspect=(r:Observation)=>{change({selected:r.id,inspect:true});setInspectText('');openPreviewPane('inspector')}
  const inspectRun=()=>{setInspectText('run');change({inspect:true});openPreviewPane('inspector')}
  const inspectDetail=(detail:string)=>{change({inspectText:'detail:'+detail,inspect:true});openPreviewPane('inspector')}
  const inspectSource=()=>{change({inspectText:'source',inspect:true});openPreviewPane('inspector')}
  const send=(message:string)=>{
    const text=message.trim();if(!text)return
    const ref=current&&s.selected===current.id?current.id:undefined
    let reply:string
    const patch:Partial<State>={chatDraft:''}
    if(s.phase==='new'){
      Object.assign(patch,{intent:text,phase:'planned',source:true})
      reply='我理解你的目标。将先以 '+data.version+' 为依据，分别检查品牌直问准确性和客户需求发现情况，保留引用、未知项和可比范围。请在 Dashboard 核对采样范围。'
    }else if(ref&&current){
      reply=current.platform+' · '+current.cohort+'：'+statusLabel[current.status]+'；'+current.answer+' 对照 '+data.version+'，引用类型 '+citeLabel[current.citation]+'。仅模拟观察，不推断真实流量或因果关系。'
    }else if(/运行|依据|进度|检查|下一次/.test(text)){
      reply='当前目标：'+s.intent+'。执行回执 '+completed+'/2，下一次 '+(task?.nextTriggerAt??'未排程 / 已完成')+'，依据 '+data.version+'。'
    }else{reply='当前完整样本 '+complete.length+'/10，品牌准确 '+accuracy+'/'+branded.length+'，需求发现 '+discovery+'/'+need.length+'；未知不计作未曝光。可在 Dashboard 检查明细及在 Decision 中处理异常。'}
    change({...patch,chatTurns:[...s.chatTurns,{role:'user',text,ref},{role:'assistant',text:reply,ref}]})
  }
  const finish=()=>{makeReport(project,observations(project,cycle,s.recovered));change({phase:'review',view:'dashboard'})}
  const scheduleNow=()=>{ensureSchedule(project);refresh(v=>v+1)}
  const advanceNow=()=>{advance(project);refresh(v=>v+1)}
  const toggleNow=()=>{toggle(project);refresh(v=>v+1)}
  const seed=()=>{const d=makeReport(project,observations(project,cycle,s.recovered));if(d)markAccepted(project,d.path);change({phase:'accepted',view:'dashboard',intent:'持续监测'+data.brand+'的 AI 发现与品牌表述准确性',source:true,choice:'继续观察'})}
  const focusException=()=>{const row=expired||deviation;if(row)change({view:'decision',selected:row.id})}
  const decide=(choice:string)=>{
    const report=makeReport(project,rows)
    change({choice})
    if(choice==='生成渠道优化方案'&&report){const draft=makeResponse(project,report);openDocument(draft.path)}
    else change({view:'dashboard',documentPath:'',sourcePath:''})
  }
  const report=latestDoc(project,'report'),response=latestDoc(project,'response')
  const match=(value:string)=>value.toLowerCase().includes(query.toLowerCase())
  return <>
    <PreviewRail title="输入与上下文">
      <div className="space-y-3">
        <AsimovSelect aria-label="模拟项目" widthMode="fill" value={project} options={[{value:'A',label:'项目 A · 澄川'},{value:'B',label:'项目 B · 星岭'}]} onValueChange={v=>selectProject(v as Project)}/>
        <input className="geo-textarea" style={{minHeight:0,padding:6}} aria-label="搜索输入" placeholder="搜索输入材料" value={query} onChange={e=>setQuery(e.target.value)}/>
        <div className="geo-subtle">Inbox · 授权输入（模拟）</div>
        {match(data.source)&&<button className="geo-railitem" onClick={()=>{change({source:true,inspect:true});setInspectText('source');openPreviewPane('inspector')}}>{data.source}<div className="geo-subtle">{data.version} · {s.source?'已接纳':'可引用'}</div></button>}
        {s.references.map(path=>getDoc(project,path)).filter(d=>d&&match(d.name)).map(d=><button key={d!.path} className="geo-railitem" onClick={()=>openDocument(d!.path)}>{d!.name}<div className="geo-subtle">已引用固定版本 · {d!.hash.slice(0,18)}…</div></button>)}
        <div className="geo-line"><div className="geo-subtle">已建立的责任</div><button className="geo-railitem" onClick={()=>view('dashboard')}>品牌 AI 可见度监测<div className="geo-subtle">{s.phase==='new'?'尚未建立':task?'周期责任已创建':'首次研究'}</div></button></div>
        <div className="geo-row"><B onClick={openContextChat}>打开 Chat</B><B onClick={openFiles}>Case 文件</B></div>
      </div>
    </PreviewRail>
    <ContextChatPane key={project} project={project}><ContextChat s={s} brand={data.brand} project={project} version={data.version} current={current} change={change} onSend={send}/></ContextChatPane>
    <PreviewInspector><div className="geo-inspector">
      <div className="geo-subtle">模拟证据 · {project} · 不属于真实平台</div>
      {inspectText==='files'?<CaseFiles project={project} selectedPath={source?.path??doc?.path??''} onOpen={openDocument} onReference={referenceDocument}/>:inspectText==='citation'&&doc?<CitationInspector doc={doc} source={source} citationId={s.citationId} selectCitation={selectCitation} openSource={openCitationSource} onReturn={()=>change({sourcePath:''})} onFiles={openFiles} onReference={()=>referenceDocument(doc.path)}/>:inspectText.startsWith('detail:')?<><h2>当前对象 · 模拟检查</h2><p className="geo-output">{inspectText.slice(7)}</p><B onClick={openContextChat}>围绕此对象讨论</B></>:inspectText==='source'?<><h2>{data.source}</h2><p>{data.claim}</p><p className="geo-mark">{data.version} · {data.digest}</p><p>授权状态：模拟授权、只读版本。</p></>:inspectText==='run'?<><h2>任务在做什么？</h2><p>{s.intent||'尚未建立目标'}</p><p>依据：{data.version} · 监测准则 v1</p><p>下一次：{task?.nextTriggerAt??'未排程 / 已完成'}</p><p>执行历史 {completed}/2 · {task?.status??'未排程'}</p>{execution.map(r=><p className="geo-mark" key={r.id}>{r.triggeredAt} · {r.occurrenceId} · {r.resultEvidenceRef}</p>)}<p>仅模拟计划与回执；未请求 AI。</p></>:current?<><h2>{current.platform} · {current.cohort} · 第 {current.cycle+1} 轮</h2><p>{statusLabel[current.status]} · {citeLabel[current.citation]}</p><p className="geo-mark">{current.id} · mock:receipt:{current.id}</p><h2>原始回答片段（模拟）</h2><p className="geo-output">{current.answer}</p><h2>引用与归因</h2><p>{current.citation==='inline'?'正文第 1 处 → 模拟来源「品牌定位」；未核实网页内容。':current.citation==='listed'?'仅列表来源，不推断为支持正文判断。':current.citation==='not_exposed'?'回答未显露引用，不代表无来源。':'没有可靠引用证据。'}</p><p className="geo-mark">{current.citation==='inline'||current.citation==='listed'?'mock-source://'+current.id+'/source-1':'无可用链接'}</p><h2>对照依据</h2><p>{data.claim}</p><p className="geo-mark">{data.version} · {data.digest}</p><p>区分样本观察与推断；不推断真实流量或因果关系。</p><B onClick={()=>{change({selected:current.id});openContextChat()}}>围绕此观察讨论</B></>:<p>选择输入、运行回执或回答查看详情。</p>}
      {inspectText!=='files'&&inspectText!=='citation'&&<div className="geo-line"><div className="geo-subtle">Outbox · Case {project}（模拟）</div><B onClick={openFiles}>浏览 Case 文件 ({documents.filter(d=>d.kind!=='source').length})</B></div>}
    </div></PreviewInspector>
    <div className="geo-main" data-testid="geo-journey">
      <div className="geo-scroll">
      {doc?<CaseDocumentCanvas key={doc.id+':'+(source?.id??'')} doc={doc} source={source} sourceParagraph={s.sourceParagraph} citationId={s.citationId} selectCitation={selectCitation} onBack={closeDocument} onFiles={openFiles} onReturn={()=>change({sourcePath:''})} revisions={documents.filter(d=>d.kind===doc.kind).length} onAccept={acceptDocument} onRevise={reviseDocument}/>:<>
      <div className="geo-split"><div><div className="geo-subtle">交互模拟 · 虚构项目 {project} · 未访问实际 AI 平台</div><h1>{s.view==='dashboard'?'品牌 AI 可见度 · SOP Dashboard':s.view==='flow'?'执行过程':'异常判断与行动'}</h1></div><div className="geo-row"><B onClick={openContextChat}>Chat</B><B onClick={inspectRun}>查看正在做什么</B></div></div>
      {s.view==='flow'&&<><p className="geo-subtle">目标：{s.intent||'尚未建立目标'} · 项目 {project}</p>
      {s.executionProjection==='workflow'?<GeoWorkflow key={project} s={s} project={project} change={change} inspect={inspectDetail} openDecision={()=>view('decision')}/>:<ScopedOperations project={project} s={s} change={change} navigate={navigate} inspect={inspectDetail} create={scheduleNow} toggle={toggleNow}/>}
      <div className="geo-controlbox"><B disabled={s.phase!=='running'||s.flowMode==='simulate'} onClick={finish}>完成模拟采集</B><B onClick={inspectRun}>核查依据和进度</B><B onClick={()=>view('dashboard')}>返回 Dashboard</B></div></>}
      {s.view==='dashboard'&&<>
        {rows.length===0?<><p className="geo-subtle">准则 v1 · 品牌直问准确性 / 需求问题发现性 · 相同队列和模式才可比较</p><div className="geo-statgrid"><Stat label="完整观察" value="—" detail="尚未采集"/><Stat label="品牌准确" value="—" detail="暂无完整样本"/><Stat label="需求发现" value="—" detail="暂无完整样本"/><Stat label="周期运行" value="—" detail="尚未排程"/></div>
          {s.phase==='new'?<section className="geo-line"><h2>尚未建立监测责任</h2><p>在右侧 Chat 表达目标或选择建议问题。熟练用户可进入现有责任示例。</p><div className="geo-row"><B onClick={openContextChat}>打开情境 Chat</B><B onClick={seed}>加载熟练用户示例</B></div></section>:<section className="geo-line"><h2>已理解的工作目标</h2><p>{s.intent}</p><p>输入：{data.source} · {data.version}</p><p>采样范围：{s.assumption}</p>{edit&&<input className="geo-textarea" aria-label="修订范围" value={s.assumption} onChange={e=>change({assumption:e.target.value})}/>}<div className="geo-row"><B onClick={()=>setEdit(!edit)}>{edit?'完成修订':'修订范围'}</B>{s.phase==='planned'&&<B onClick={()=>change({phase:'running',view:'flow'})}>开始模拟研究</B>}{s.phase==='running'&&<B onClick={()=>view('flow')}>查看进度</B>}</div></section>}
          </>:<>
          <p className="geo-subtle">准则 v1 · 品牌直问准确性 / 需求问题发现性 · 相同队列和模式才可比较 · 非用户流量</p>
          <div className="geo-statgrid"><Stat label="完整观察" value={complete.length+'/10'} detail="未知及部分不计作零"/><Stat label="品牌准确" value={accuracy+'/'+branded.length} detail="完整品牌样本"/><Stat label="需求发现" value={discovery+'/'+need.length} detail="完整需求样本"/><Stat label="周期运行" value={completed+'/2'} detail="模拟 5 分钟间隔"/></div>
          <section className="geo-line"><div className="geo-split"><div><h2>日常监测</h2><p>{task?task.status==='enabled'?'运行中 · 下次 '+task.nextTriggerAt:task.status==='paused'?'已暂停后续触发':'有限周期已完成':'尚未创建周期责任'}</p></div><div className="geo-row">{!task?<B onClick={scheduleNow}>创建周期任务</B>:<B disabled={task.status==='disabled'} onClick={toggleNow}>{task.status==='paused'?'恢复':'暂停'}</B>}<B onClick={()=>navigate('/operations-preview')}>在 Operations 查看</B><B onClick={()=>change({view:'flow',executionProjection:'schedules'})}>查看当前责任运营</B></div></div>
          <div className="geo-row"><B disabled={!task||task.status!=='enabled'} onClick={advanceNow}>前进 5 分钟（模拟）</B><B disabled={!task||task.status!=='enabled'} onClick={()=>{save('virtual-reopen',project);location.reload()}}>模拟离开与重新打开</B></div><p className="geo-note">模拟时钟而非后台实跑。重新打开时合成剩余有限周期，常规完成不弹窗、不抢焦点。</p></section>
          <section className="geo-line"><h2>需要关注</h2>{expired||deviation?<div className="geo-exception"><p className="geo-bad">{expired?'豆包登录过期，样本缺失；需恢复后再比较。':'豆包观察与定位不一致：自动合规认证。'}</p><div className="geo-row"><B onClick={()=>inspect((expired||deviation)!)}>查看具体观察</B><B onClick={focusException}>在决策中处理</B></div></div>:<p>无新的重大偏差。部分、未知和提交不明记录仍保留在明细。</p>}</section>
          <section className="geo-line"><div className="geo-split"><h2>平台 / 问题队列</h2><AsimovSelect aria-label="筛选平台" value={s.filter} options={['全部',...platforms].map(x=>({value:x,label:x}))} onValueChange={v=>change({filter:v})}/></div><div className="geo-table-wrap"><table className="geo-table"><thead><tr><th>平台</th><th>队列</th><th>观察</th><th>结果</th><th>引用</th></tr></thead><tbody>{filtered.map(r=><tr key={r.id} data-selected={r.id===s.selected}><td><button onClick={()=>inspect(r)}>{r.platform}</button></td><td>{r.cohort}</td><td>{statusLabel[r.status]}</td><td>{r.status!=='complete'?'未知':r.cohort==='品牌'?(r.accurate?'准确':'偏差'):(r.mention?'已发现':'未发现')}</td><td><button onClick={()=>inspect(r)}>{citeLabel[r.citation]}</button></td></tr>)}</tbody></table></div><p className="geo-note">轮次 {cycle+1} · 同一队列 10 个固定模拟问题；仅豆包周期回执在 Operations 中模拟，不将其他平台的静态比较数据冒充周期执行。</p></section>
          <section className="geo-line"><h2>Case 交付成果</h2><div className="geo-row"><B onClick={()=>view('decision')}>评估行动</B><B onClick={createResearchReport}>生成新研究报告版本</B><B onClick={openFiles}>打开 File Explorer</B></div>{report&&<p className="geo-subtle">研究报告：{report.name} · {report.accepted?'已接纳':'待接纳'}</p>}{response&&<><p className="geo-subtle">应对方案：{response.name} · {response.accepted?'已接纳':'待核查'}</p><div className="geo-row">{documents.filter(d=>d.kind==='channel'&&d.decisionRef===response.decisionRef).map(d=><B key={d.id} onClick={()=>openDocument(d.path)}>{d.name}</B>)}</div><p className="geo-subtle">自有官网、公众号、小红书优先准备可授权草稿；社区及媒体按真实信源核实。正式发表与草稿准备是独立状态；无发布回执不得进入效果复测。</p></>}</section>
        </>}
      </>}
      {s.view==='decision'&&<><p>基于当前观察与 {data.version}，不是对模型行为的因果证明。</p>{expired&&!s.recovered?<div className="geo-exception"><h2>登录过期</h2><p>未得到可靠回答。避免重复提交；仅在确认授权恢复后重新核对。</p><B onClick={()=>change({recovered:true})}>模拟恢复授权并核对</B></div>:deviation?<div className="geo-exception"><h2>品牌描述存在偏差</h2><p>{deviation.answer}</p><p>定位：{data.claim}</p><B onClick={()=>inspect(deviation)}>查看精确出处</B></div>:<p>暂无完整样本显示重大偏差；不排除缺失样本中的问题。</p>}{s.decisionProjection==='argument'||s.decisionProjection==='alternatives'?<GeoDecisionBasis project={project} s={s} rows={rows} inspect={inspect} inspectSource={inspectSource} inspectGap={()=>inspectDetail('所选依据当前不可用')} decide={decide}/>:<GeoDynamics key={project} project={project} s={s} change={change} inspect={inspectDetail}/>}{s.decisionProjection!=='alternatives'&&<div className="geo-line"><h2>可选行动</h2><div className="geo-controlbox"><B onClick={()=>decide('继续观察')}>继续观察，不采取外部行动</B><B onClick={()=>decide('生成渠道优化方案')}>生成渠道优化方案</B><B onClick={()=>decide('独立核对')}>独立核对</B></div><p className="geo-subtle">无自动发布；需要可比后续证据才评价优化效果。</p></div>}<B onClick={()=>view('dashboard')}>返回原 Dashboard</B></>}
      </>}
      </div>
      <AsimovCenterRailFooter><AsimovCenterRailSelect label="VIEW" value={s.view} options={views} onValueChange={v=>view(v as View)} aria-label="工作视图"/>{s.view==='flow'&&<><AsimovCenterRailDivider/><AsimovCenterRailSelect label="PROJECTION" value={s.executionProjection} options={executionProjections} onValueChange={v=>change({executionProjection:v as ExecutionProjection})} aria-label="执行过程投影"/></>}{s.view==='decision'&&<><AsimovCenterRailDivider/><AsimovCenterRailSelect label="PROJECTION" value={s.decisionProjection} options={decisionProjections} onValueChange={v=>change({decisionProjection:v as DecisionProjection})} aria-label="决策投影"/></>}<AsimovCenterRailDivider/><AsimovCenterRailText>{project} · {data.version}</AsimovCenterRailText></AsimovCenterRailFooter>
    </div>
  </>
}


