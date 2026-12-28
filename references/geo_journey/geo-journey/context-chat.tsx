import { useLayoutEffect,useState,type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { registry } from 'geo:registry'
import { $layoutTree,isPaneVisible,revealTreePane,setNarrowPaneReveal } from 'preview:tree'
import { revealAsimovPaneOnNarrow,setFileBrowserOpen } from 'preview:layout'
import { OperationsPreviewChatComposer } from 'geo:chat-composer'
import { Button } from '@/components/ui/button'
import { load,save,type Project,type State,type Observation } from './simulation'
import { lastGeneralIntent } from './chat-sandbox'

const paneId='geo-contextual-chat'
export function openContextChat(){revealTreePane(paneId);revealAsimovPaneOnNarrow(paneId)}
function visibleTab(node:ReturnType<typeof $layoutTree.get>):string|null{
 if(!node)return null
 if(node.type==='group')return node.panes.includes(paneId)?node.active:null
 for(const child of node.children){const found=visibleTab(child);if(found)return found}
 return null
}
function savedPane():string{
 const active=visibleTab($layoutTree.get())
 return active&&isPaneVisible(active)?active:'closed'
}
export function ContextChatPane({project,children}:{project:Project;children:ReactNode}){
 const [host,setHost]=useState<HTMLDivElement|null>(null)
 useLayoutEffect(()=>{
   // Register content in the existing global contextual stack, not an app-local rail.
   const remove=registry.register({
     id:paneId,area:'panes',title:'Chat',
     data:{placement:'right',collapsible:true,dock:{pane:'inspector',pos:'center'},tabTitle:()=> 'Chat'},
     render:()=> <div data-testid="geo-contextual-chat" className="h-full min-h-0 min-w-0 overflow-hidden" ref={setHost}/>,
   })
   const saved=load<string>('right-pane-'+project,'geo-contextual-chat')
   const frame=requestAnimationFrame(()=>{
     if(saved==='closed'){setFileBrowserOpen(false);return}
     if(saved===paneId)openContextChat()
     else if(saved==='inspector'){revealTreePane('inspector');revealAsimovPaneOnNarrow('inspector')}
     else{revealTreePane(saved);revealAsimovPaneOnNarrow(saved)}
   })
   return ()=>{
     cancelAnimationFrame(frame)
     save('right-pane-'+project,savedPane())
     setNarrowPaneReveal(current=>current?.id===paneId?null:current)
     remove()
   }
 },[project])
 return host?createPortal(children,host):null
}
export function ContextChat({s,brand,project,version,current,change,onSend}:{s:State;brand:string;project:Project;version:string;current?:Observation;change:(patch:Partial<State>)=>void;onSend:(message:string)=>void}){
 const adopted=s.phase==='new'?lastGeneralIntent(brand):undefined
 const suggestions=s.phase==='new'?[
   ...(adopted?[{label:'接续通用对话意图',text:adopted}]:[]),
   {label:'了解 '+brand+' 在 AI 中的曝光与准确性',text:'我想了解 '+brand+' 在中国主流 AI 中是否被正确描述、在客户需求提问中能否被发现，以及如何持续监测。'},
   {label:'检查品牌回答中的引用来源',text:'分析 '+brand+' 在五个主流 AI 网页端的回答及引用来源。'},
 ]:s.phase==='planned'?[{label:'检查采样范围',text:'检查目前的品牌与需求问题队列以及范围。'}]:s.phase==='running'?[{label:'了解执行进度',text:'你现在在做什么？依据是什么？'}]:[
   ...(current&&s.selected===current.id?[{label:'分析 '+current.platform+' 的所选观察',text:'请分析当前选中观察 '+current.id+'：回答、引用与品牌定位的偏差。'}]:[]),
   {label:'分析品牌曝光变化',text:'分析 '+brand+' 当前的品牌探索与需求发现情况，并解释可比范围。'},
   {label:'哪些偏差值得干预？',text:'哪些偏差或缺失值得干预？请说明依据和可选行动。'},
   {label:'检查下一次监测',text:'当前责任的运行状态和下一次检查是什么？'},
 ]
 return <section className="geo-context-chat h-full min-h-0 flex flex-col">
   <div className="geo-context-scope px-3 py-2 text-xs"><span className="geo-subtle">当前范围</span><div>GEO · {brand} · 项目 {project}</div><div className="geo-subtle">{version}{s.selected&&current?.id===s.selected?' · '+current.platform+' / '+current.cohort:''} · 模拟</div></div>
   <div className="min-h-0 flex-1 overflow-auto px-3 py-2">
     {s.chatTurns.length===0&&<p className="geo-subtle">围绕当前业务目标讨论，无需重复描述项目。</p>}
     {s.chatTurns.map((turn,i)=><div className="geo-context-turn" data-role={turn.role} key={i}><div className="geo-subtle">{turn.role==='user'?'你':'司序 · 模拟'}</div><p>{turn.text}</p>{turn.ref&&<p className="geo-mark">{turn.ref}</p>}</div>)}
   </div>
   {!s.chatDraft.trim()&&<div className="geo-context-suggestions px-3 pb-2" aria-label="情境提示建议">{suggestions.slice(0,3).map(item=><Button key={item.label} className="w-full h-auto min-h-7 justify-start text-left whitespace-normal py-1" variant="secondary" size="sm" onClick={()=>change({chatDraft:item.text})}>{item.label}</Button>)}</div>}
   <OperationsPreviewChatComposer zh={true} value={s.chatDraft} onChange={chatDraft=>change({chatDraft})} onSend={onSend} inputLabel="应用情境对话" voiceLabel="语音设置" voiceUnavailable="离线 Mock 不执行语音或模型请求。"/>
 </section>
}
