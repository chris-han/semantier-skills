import {useMemo,useState,useCallback} from 'react'
import {Button} from '@/components/ui/button'
import {FileExplorerSidebar} from '@/components/file-explorer'
import {DocumentRendererSlot,type ResolvedRenderTarget} from '@/screens/source-evidence/document-renderer-slot'
import {projectEvidencePresentations} from '@/screens/source-evidence/evidence-presentation'
import {resolveSourceEvidenceViewerConfig} from '@/server/source-evidence-viewer-config'
import type {SourceDocumentPresentation} from '@/contracts/source-document'
import type {EvidencePresentationInput} from '@/screens/source-evidence/evidence-presentation'
import {caseDocs,deliverableFolder,getDoc,mime,type CaseDoc,type CitationSource} from './case-documents'
import type {Project} from './simulation'

const cfg=resolveSourceEvidenceViewerConfig()
const B=({children,onClick,disabled=false}:{children:React.ReactNode;onClick:()=>void;disabled?:boolean})=><Button size="sm" variant="secondary" onClick={onClick} disabled={disabled}>{children}</Button>
export function CaseFiles({project,selectedPath,onOpen,onReference}:{project:Project;selectedPath:string;onOpen:(path:string)=>void;onReference:(path:string)=>void}){
 const list=caseDocs(project)
 return <section data-testid="geo-case-files" className="geo-case-files">
   <p className="geo-note">Case {project} · 同一模拟文件服务。只读文件树；真实 FileX 同步和文件变更未接入。</p>
   <FileExplorerSidebar key={project+':'+list.length} collapsed={false} onToggle={()=>{}} previewMode="external" selectedPath={selectedPath} focusPath={deliverableFolder(project)} onSelectEntry={e=>{if(e.type==='file')onOpen(e.path)}} onInsertReference={value=>onReference(value.replace(/^See file: workspace\//,''))} className="w-full min-w-0 border-0"/>
 </section>
}
export function CaseDocumentCanvas({doc,source,sourceParagraph,citationId,selectCitation,onBack,onFiles,onReturn,revisions,onAccept,onRevise}:{doc:CaseDoc;source?:CaseDoc;sourceParagraph:number;citationId:string;selectCitation:(id:string)=>void;onBack:()=>void;onFiles:()=>void;onReturn:()=>void;revisions:number;onAccept:()=>void;onRevise:()=>void}){
 const shown=source??doc
 const [resolved,setResolved]=useState<ResolvedRenderTarget[]>([])
 const presentation:SourceDocumentPresentation=useMemo(()=>({sourceIdentityRef:shown.id,documentName:shown.name,source:{sourceIdentityRef:shown.id,tenantId:'mock-tenant',workspaceId:'mock-workspace:'+shown.project,sourceHash:shown.hash,sourceVersion:'r'+shown.revision,mediaType:mime},contentUrl:'/api/contextgraph/source-documents/'+encodeURIComponent(shown.id)+'/content',readOnly:true}),[shown.id,shown.hash])
 const range=(paragraph:number)=>({kind:'docx_structural_range' as const,structuralPath:['paragraph:'+paragraph],startOffset:0,endOffset:shown.paragraphs[paragraph]?.length??0,exactText:shown.paragraphs[paragraph]??''})
 const anchors=useMemo(()=>{
   const values:EvidencePresentationInput[]=source?[{findingId:'source',evidenceRef:shown.id+':p'+sourceParagraph,anchorRef:'paragraph:'+sourceParagraph,text:shown.paragraphs[sourceParagraph],location:range(sourceParagraph)}]:doc.citations.map(c=>({findingId:c.id,evidenceRef:doc.id+':citation:'+c.id,anchorRef:'paragraph:'+c.paragraph,text:doc.paragraphs[c.paragraph],location:range(c.paragraph)}))
   return projectEvidencePresentations(values,null)
 },[doc.id,shown.id,sourceParagraph])
 const selected=source?anchors[0]:anchors.find(a=>a.findingId===citationId)
 const activate=useCallback((ref:string)=>{const c=doc.citations.find(c=>ref===doc.id+':citation:'+c.id);if(c)selectCitation(c.id)},[doc.id,selectCitation])
 const canAccept=doc.kind!=='source'&&!doc.accepted&&!doc.citations.some(c=>c.status==='证据不足')&&doc.citations.every(c=>resolved.some(r=>r.evidenceRef===doc.id+':citation:'+c.id&&r.state==='exact'))
 return <section data-testid="geo-document-canvas" className="geo-document-canvas">
   <div className="geo-split"><div><h1>{shown.name}</h1><p className="geo-subtle">Case {doc.project} · {shown.kind==='source'?'冻结来源':shown.accepted?'已接纳':'待接纳'} · r{shown.revision} · 模拟只读原文</p></div><div className="geo-row"><B onClick={onFiles}>Case 文件</B><B onClick={source?onReturn:onBack}>{source?'返回文案 / 报告':'返回工作台'}</B></div></div>
   {source&&<p className="geo-note">引述 {citationId} 的精确原文 · {shown.hash.slice(0,24)}…</p>}
   {!source&&doc.kind!=='source'&&<div className="geo-row"><B disabled={!canAccept} onClick={onAccept}>{doc.accepted?'已接纳':doc.kind==='report'?'接纳研究报告':doc.kind==='channel'?'接纳渠道文案':'接纳应对方案'}</B>{doc.kind==='response'&&doc.citations.some(c=>c.status==='证据不足')&&<B onClick={onRevise}>删除无依据候选句并生成修订版</B>}<span className="geo-subtle">版本数 {revisions} · {resolved.filter(r=>r.state==='exact').length}/{anchors.length} 原文锚点已解析</span></div>}
   <div className="geo-doc-renderer" data-testid="geo-flyfish">
     <DocumentRendererSlot key={shown.id} allocated zh presentation={presentation} viewerConfig={cfg} evidenceMode="evidence_set" evidencePresentations={anchors} selectedEvidenceRef={selected?.evidenceRef} selectedAnchorRef={selected?.anchorRef} presentationLocation={selected?.location??undefined} evidenceActivation={source?undefined:{label:ref=>{const c=doc.citations.find(x=>ref===doc.id+':citation:'+x.id);return c?'核查引述 '+c.id:undefined},activate}} onResolutionChange={setResolved}/>
   </div>
 </section>
}
export function CitationInspector({doc,citationId,source,selectCitation,openSource,onReturn,onFiles,onReference}:{doc:CaseDoc;citationId:string;source?:CaseDoc;selectCitation:(id:string)=>void;openSource:(s:CitationSource)=>void;onReturn:()=>void;onFiles:()=>void;onReference:()=>void}){
 const citation=doc.citations.find(c=>c.id===citationId)
 return <section data-testid="geo-citation-inspector" className="geo-inspector">
  <div className="geo-split"><h2>Citation Lineage</h2><B onClick={onFiles}>Case 文件</B></div>
  <p className="geo-note">{doc.name} · {doc.hash.slice(0,24)}…</p>
  {doc.decisionRef&&<p className="geo-note">决策：生成渠道优化方案 · 研究依据 {doc.reportRef}</p>}
  {doc.supersedes&&<p className="geo-note">修订自 {doc.supersedes}（原版保留）</p>}
  {doc.citations.length>0&&<div className="geo-line"><div className="geo-row">{doc.citations.map(c=><Button key={c.id} size="sm" variant={c.id===citationId?'secondary':'ghost'} aria-pressed={c.id===citationId} aria-label={'选择引述 '+c.id} onClick={()=>selectCitation(c.id)}>[{c.id}]</Button>)}</div></div>}
  {citation?<><h2>引述 [{citation.id}] · {citation.status}</h2><p className="geo-output">{doc.paragraphs[citation.paragraph]}</p><p>{citation.note}</p><h2>来源与精确位置</h2>{citation.sources.length?citation.sources.map(r=>{const d=getDoc(doc.project,r.path);const valid=d?.hash===r.hash;return <div className="geo-line" key={r.path+':'+r.paragraph}><p>{r.role} · {r.label}</p><p className="geo-subtle">{d?.name??'来源不可用'} · 段 {r.paragraph+1}</p><p className="geo-output">{valid?d?.paragraphs[r.paragraph]:'固定版本不可用'}</p><B disabled={!valid} onClick={()=>openSource(r)}>定位原文 · {r.label}</B></div>}):<p className="geo-note">无可用来源；不编造事实、新闻或法律引用。</p>}{source&&<B onClick={onReturn}>返回引述 [{citation.id}]</B>}</>:<p>当前文件没有可核查的引用项。请选择成果文档。</p>}
  {doc.accepted&&doc.kind!=='source'&&<B onClick={onReference}>引用此版本至当前输入</B>}
 </section>
}
