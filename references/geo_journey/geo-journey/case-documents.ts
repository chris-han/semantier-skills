// Isolated mock leaf service: actual DOCX fixture bytes and exact hashes; no Runtime/FileX writes.
import { fixtureDocx } from '../shared/fixture-docx'
import { sha256 } from '@noble/hashes/sha2.js'
import { load,save,projects,type Project,type Observation } from './simulation'
import type { FileEntry } from '@/components/file-explorer/file-explorer-sidebar'

export const mime='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
export type CitationSource={path:string;hash:string;paragraph:number;role:'支持'|'反证'|'限制';label:string}
export type Citation={id:string;paragraph:number;status:'已核实（模拟）'|'证据不足'|'范围限定';sources:CitationSource[];note:string}
export type CaseDoc={id:string;path:string;name:string;project:Project;kind:'report'|'response'|'channel'|'source';channel?:string;planRef?:string;revision:number;hash:string;bytes:string;paragraphs:string[];citations:Citation[];snapshot?:string;decisionRef?:string;reportRef?:string;supersedes?:string;accepted:boolean}
const storeKey=(p:Project)=>'case-docs-v1:'+p
export const caseRoot=(p:Project)=>'Case '+p+' · '+projects[p].brand
export const deliverableFolder=(p:Project)=>caseRoot(p)+'/Deliverables'
export const sourceFolder=(p:Project)=>caseRoot(p)+'/输入与证据'
export const caseDocs=(p:Project)=>load<CaseDoc[]>(storeKey(p),[])
export const getDoc=(p:Project,path:string)=>caseDocs(p).find(d=>d.path===path)
const toBase64=(bytes:Uint8Array)=>btoa(Array.from(bytes,b=>String.fromCharCode(b)).join(''))
export const docBytes=(d:CaseDoc)=>Uint8Array.from(atob(d.bytes),c=>c.charCodeAt(0))
const hash=(bytes:Uint8Array)=>'sha256:'+Array.from(sha256(bytes),x=>x.toString(16).padStart(2,'0')).join('')
function record(p:Project,kind:CaseDoc['kind'],name:string,revision:number,paragraphs:string[],citations:Citation[],meta:Partial<CaseDoc>={}):CaseDoc{
 const path=(kind==='source'?sourceFolder(p):deliverableFolder(p))+'/'+name
 const previous=getDoc(p,path);if(previous)return previous
 const bytes=fixtureDocx(paragraphs)
 const doc:CaseDoc={id:p+':'+kind+':'+name,path,name,project:p,kind,revision,hash:hash(bytes),bytes:toBase64(bytes),paragraphs,citations,accepted:kind==='source',...meta}
 save(storeKey(p),[...caseDocs(p),doc]);return doc
}
export function markAccepted(p:Project,path:string){
 const found=getDoc(p,path)
 if(!found||found.kind==='source'||found.citations.some(c=>c.status==='证据不足'))return false
 save(storeKey(p),caseDocs(p).map(d=>d.path===path?{...d,accepted:true}:d));return true
}
const ref=(d:CaseDoc,n:number,role:CitationSource['role'],label:string):CitationSource=>({path:d.path,hash:d.hash,paragraph:n,role,label})
const next=(p:Project,kind:CaseDoc['kind'])=>1+Math.max(0,...caseDocs(p).filter(d=>d.kind===kind).map(d=>d.revision))
export function latestDoc(p:Project,kind:CaseDoc['kind']){return caseDocs(p).filter(d=>d.kind===kind).at(-1)}
export function makeReport(p:Project,rows:Observation[],force=false){
 if(!rows.length)return undefined
 const brand=projects[p],snapshot=JSON.stringify(rows.map(r=>[r.id,r.status,r.answer,r.citation,r.mention,r.accurate]))
 const old=latestDoc(p,'report')
 if(!force&&old?.snapshot===snapshot)return old
 const revision=next(p,'report')
 const complete=rows.filter(r=>r.status==='complete'),branded=complete.filter(r=>r.cohort==='品牌'),need=complete.filter(r=>r.cohort==='需求')
 const metrics='完整样本 '+complete.length+'/'+rows.length+'；品牌准确 '+branded.filter(r=>r.accurate).length+'/'+branded.length+'；需求发现 '+need.filter(r=>r.mention).length+'/'+need.length+'。'
 const bad=rows.find(r=>r.accurate===false),sample=bad??complete.find(r=>r.cohort==='品牌')
 const brandDoc=record(p,'source','授权品牌定位-'+brand.version+'.docx',1,['授权品牌定位（模拟）',brand.claim,'版本 '+brand.version+'；虚构品牌、非真实机构。'],[])
 const sampleDoc=record(p,'source','采样回执-r'+revision+'.docx',revision,['固定样本回执（模拟）',metrics,...rows.map(r=>r.id+' · '+r.platform+' · '+r.status+' · '+r.answer+' · 引用类型 '+r.citation),'未完整采集的样本不可视为未曝光；无真实用户流量。'],[])
 const sampleIndex=sample?2+rows.indexOf(sample):1
 const summary=bad?'观察到局部品牌表述偏差：'+bad.answer:sample?'当前完整样本中的示例：'+sample.answer:'当前没有完整品牌回答。'
 const paragraphs=['GEO 研究报告 · '+brand.brand+' · r'+revision,'【1】'+metrics,'【2】'+summary,'【3】授权品牌定位：'+brand.claim+'。','【4】仅为固定合成样本；缺失和不确定项不能计为零。未采集真实新闻、法规或用户流量，不作因果或合规认定。']
 const citations:Citation[]=[
  {id:'1',paragraph:1,status:'已核实（模拟）',sources:[ref(sampleDoc,1,'支持','固定样本统计回执')],note:'分母仅为当前已固定样本与完整队列。'},
  {id:'2',paragraph:2,status:sample?'已核实（模拟）':'范围限定',sources:[ref(sampleDoc,sampleIndex,'支持','精确回答或缺口'),ref(brandDoc,1,bad?'反证':'限制','授权品牌定位')],note:'回答观察不等于外部事实；逐条核对。'},
  {id:'3',paragraph:3,status:'已核实（模拟）',sources:[ref(brandDoc,1,'支持','授权定位版本')],note:'只证明给定模拟品牌材料写了什么。'},
  {id:'4',paragraph:4,status:'范围限定',sources:[ref(sampleDoc,sampleDoc.paragraphs.length-1,'限制','采样限制')],note:'不存在可引用的真实新闻或法条；未作实际核查。'}
 ]
 return record(p,'report','GEO 研究报告-r'+revision+'.docx',revision,paragraphs,citations,{snapshot,supersedes:old?.id})
}
const channelCandidates=[
 {id:'website',name:'官网 FAQ',condition:'确认自有站点、编辑权限及真实内容缺口后，优先更新权威原页。',steps:'Agent：查找产品介绍或 FAQ 原页 → 生成代码/CMS 草稿及可审阅 diff → 检查抓取权限、材料链接及预览 → 经既有发布授权提交，记录版本/URL。',draft:(name:string,claim:string)=>'问：'+name+'提供什么服务？答：'+name+'提供'+claim+'。服务范围以最新官方说明为准。'},
 {id:'wechat',name:'公众号',condition:'确认自有公众号、当前账号及草稿权限；未验证真实引用渠道。',steps:'Agent：生成可排版 Word 和封面材料 → 在既有 Embedded Browser 打开公众号后台 → 导入 Word、核对标题/正文/图片和草稿回执 → 保持待用户发表。没有草稿权限则交付本地包。当前仅为模拟指引，未上传。',draft:(name:string,claim:string)=>'如何正确理解'+name+'的服务范围？'+name+'提供'+claim+'。企业选择服务前，应根据业务需求核对官方产品说明和适用边界。本文仅说明品牌定位，不作资质保证。'},
 {id:'xiaohongshu',name:'小红书',condition:'确认自有创作者账号、真实适用场景及编辑权限；未验证真实引用渠道。',steps:'Agent：生成图文标题、正文及真实配图素材清单 → 在原生 Embedded Browser 进入创作者编辑器 → 填写、上传并预览 → 核对草稿是否保存；未确认则保留待处理，不重复创建、不自动发表。',draft:(name:string,claim:string)=>'选型先看服务边界：'+name+'提供'+claim+'。先明确实际业务问题，再对照官方产品说明；不把宣传语言当作认证证明。'},
 {id:'community',name:'知乎问答',condition:'仅在真实引用或客户需求证据支持该渠道且有合法账号权限时采用；当前未观察到真实渠道域名。',steps:'定位真实相关问题 → 从品牌官方身份如实回答 → 引述官网已核实材料；不冒充用户或刷评论 → 记录原问题及答复 URL。',draft:(name:string,claim:string)=>'选型时请先明确业务需求与服务边界。以'+name+'为例，其定位为'+claim+'；建议对照官方产品说明判断适用性。'},
 {id:'media',name:'媒体更正函',condition:'仅在确认真实报道存在具体错误且授权联系媒体时采用；当前只观察到模拟 AI 回答，不是实际报道。',steps:'定位原报道及错误段落 → 核对原文、日期及权威资料 → 通过正式编辑渠道提交具体更正请求 → 记录回执、是否更正和新版本。',draft:(name:string,claim:string)=>'您好，如贵方材料涉及'+name+'的服务范围，请核对如下表述：'+name+'提供'+claim+'。如原报道存在对应差异，烦请以可核验材料为准核实并更正。未确认具体报道前请勿发送。'}
] as const
export function makeResponse(p:Project,report:CaseDoc){
 const brand=projects[p],revision=next(p,'response'),old=latestDoc(p,'response')
 const position=report.citations.find(c=>c.id==='3')!.sources
 const observation=report.citations.find(c=>c.id==='2')!.sources.filter(s=>s.role==='支持')
 const reportBasis=[ref(report,2,'支持','固定研究报告')]
 const decisionRef='mock:'+p+':decision:'+report.id+':channel-optimization'
 const body=['渠道优化应对方案 · '+brand.brand+' · r'+revision+'（内部方案）','【1】目标：修正已观察的品牌描述偏差；改善可发现性是待验证目标，非已取得效果。','【2】统一事实底稿：'+brand.brand+'提供'+brand.claim+'。','【3】待核查候选句：本品牌已获国家级认证（无核实材料，禁止作为对外事实）。','【4】当前只有合成回答与授权定位；真实引用域名、新闻、法条、渠道偏好与编辑权均未核实。以下为候选行动，不是已验证渠道推荐。',...channelCandidates.map(c=>c.name+' · '+c.condition+' 操作：'+c.steps+' 配套文案见 Case 文件「'+c.name+'-文案-r'+revision+'.docx」。'),'复测：仅在有授权的实际变更及发布回执后，以原固定问题、相同引擎/模式与可比条件复采多轮；分别比较品牌表述准确、需求发现、引用来源及未知，不能将变化直接归因于发布。']
 const citations:Citation[]=[
   {id:'1',paragraph:1,status:'已核实（模拟）',sources:[...observation,...reportBasis],note:'本次选定回答仅为模拟观察；改善目标为假设。'},
   {id:'2',paragraph:2,status:'已核实（模拟）',sources:position,note:'对应品牌定位原句；未对外核实。'},
   {id:'3',paragraph:3,status:'证据不足',sources:[],note:'没有官方资质记录或有效法条。应删除，或补充经授权核查的原始证据。'},
   {id:'4',paragraph:4,status:'范围限定',sources:[],note:'没有真实渠道或可执行授权；不得自动发布。'}
 ]
 const plan=record(p,'response','应对方案-r'+revision+'.docx',revision,body,citations,{reportRef:report.id,decisionRef,supersedes:old?.id})
 for(const c of channelCandidates){
   record(p,'channel',c.name+'-文案-r'+revision+'.docx',revision,[c.name+' · '+brand.brand+'（内部候选，未授权发布）','操作前提：'+c.condition,'操作指引：'+c.steps,'【1】拟用文案：'+c.draft(brand.brand,brand.claim),'【2】依据：仅使用授权定位模拟材料；真实渠道、法律、新闻、数据均待核验。'],[
   {id:'1',paragraph:3,status:'已核实（模拟）',sources:position,note:'品牌服务范围源于固定授权定位；建议性操作不是已核验事实。'},
   {id:'2',paragraph:4,status:'范围限定',sources:reportBasis,note:'候选渠道而非已观察信源，禁止从引擎产品名称推断渠道。'}
   ],{reportRef:report.id,decisionRef,planRef:plan.id,channel:c.id,supersedes:caseDocs(p).filter(d=>d.kind==='channel'&&d.channel===c.id).at(-1)?.id})
 }
 return plan
}
export function reviseResponse(p:Project,old:CaseDoc){
 if(old.kind!=='response'||!old.citations.some(c=>c.status==='证据不足'))return old
 const revision=next(p,'response')
 const rejected=new Set(old.citations.filter(c=>c.status==='证据不足').map(c=>c.paragraph))
 const paragraphs=old.paragraphs.filter((_,i)=>!rejected.has(i));paragraphs[0]='渠道优化应对方案 · '+projects[p].brand+' · r'+revision+'（内部方案）'
 const citations=old.citations.filter(c=>!rejected.has(c.paragraph)).map(c=>({...c,paragraph:c.paragraph-[...rejected].filter(i=>i<c.paragraph).length}))
 return record(p,'response','应对方案-r'+revision+'.docx',revision,paragraphs,citations,{reportRef:old.reportRef,decisionRef:old.decisionRef,supersedes:old.id})
}
export function caseTree(p:Project):FileEntry[]{
 const children=(kind:'source'|'deliverable')=>caseDocs(p).filter(d=>kind==='source'?d.kind==='source':d.kind!=='source').map(d=>({name:d.name,path:d.path,type:'file' as const}))
 return [{name:caseRoot(p),path:caseRoot(p),type:'folder',children:[{name:'Deliverables',path:deliverableFolder(p),type:'folder',children:children('deliverable')},{name:'输入与证据',path:sourceFolder(p),type:'folder',children:children('source')}]}]
}
