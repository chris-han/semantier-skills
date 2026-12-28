// Install ONLY inside the isolated GEO preview. Real renderer and native Workspace port
// use their normal API contracts, but no request is forwarded to a signed backend.
import '../shared/sandbox'
import { load,save,type Project } from './simulation'
import {caseDocs,caseTree,docBytes,mime} from './case-documents'

type Row={id:number;role:'user'|'assistant';content:string;metadata?:Record<string,unknown>}
type Session={key:string;title:string;createdAt:number;updatedAt:number;source:'web';messages:Row[];creation:string}
const list=()=>load<Session[]>('general-sessions',[])
export function lastGeneralIntent(brand:string){
  return list().flatMap(s=>s.messages).filter(m=>m.role==='user'&&m.content.includes(brand)&&/AI|GEO|品牌|可见度|曝光/i.test(m.content)).at(-1)?.content
}
const isolatedFetch=window.fetch.bind(window)
const json=(value:unknown,status=200)=>Response.json(value,{status})
const unavailable=()=>json({detail:'仅模拟预览；该功能未接入真实服务。'},404)
window.fetch=async(input,init)=>{
  const req=new Request(input,init)
  const url=new URL(req.url)
  if(url.origin!==location.origin)return json({detail:'preview only'},403)
  const path=url.pathname.replace(/^\/api\/semantier-proxy/,'')
  if(req.method==='GET'){
    const project=load<Project>('current-project','A')
    if(path==='/api/files'&&url.searchParams.get('action')==='list')return json({entries:caseTree(project)})
    const docMatch=path.match(/^\/api\/contextgraph\/source-documents\/([^/]+)\/content$/)
    if(docMatch||path==='/api/files'){
      const doc=caseDocs(project).find(d=>docMatch?d.id===decodeURIComponent(docMatch[1]):d.path===url.searchParams.get('path'))
      return doc?new Response(docBytes(doc),{headers:{'Content-Type':mime,'Content-Disposition':'inline; filename="document.docx"'}}):unavailable()
    }
    if(path==='/auth/context')return json({authenticated:true,profile_completed:true,workspace_slug:'模拟工作区',organization_id:'demo-org',membership_status:'active',workspace:{id:'demo',slug:'模拟工作区'},user:{user_id:'preview',name:'模拟用户',workspace_id:'demo'},account_provisioning:{inference_ready:true}})
    if(path==='/api/billing/state'||path==='/api/billing/commerce/state')return json({schema_version:'semantier.billing.v2',backend:'semantier',environment:'DEVELOPMENT',account_provisioning:{local_status:'READY',inference_ready:true,reason:null},capabilities:{can_read_usage:false,can_manage_billing:false,can_charge:false}})
    if(path==='/api/sessions')return json({sessions:list().map(({messages,creation,...row})=>row)})
    const match=path.match(/^\/api\/sessions\/([^/]+)\/messages$/)
    if(match){const session=list().find(s=>s.key===decodeURIComponent(match[1]));return session?json({session_id:session.key,messages:session.messages,pagination:{has_more:false,next_cursor:null}}):unavailable()}
    if(path==='/api/profiles')return json({profiles:[{name:'default',path:'default'}]})
    if(path==='/api/model/info')return json({model:'模拟预览',provider:'offline'})
    if(path==='/api/model/options')return json({provider:'offline',model:'模拟预览',providers:[],models:[]})
    if(path==='/system/plugins'||path==='/api/system/plugins')return json({plugins:[]})
    return isolatedFetch(req)
  }
  if(req.method==='POST'&&url.searchParams.get('owner')==='sessiondb'){
    const data=await req.json()
    if(path==='/api/sessions'){
      if(typeof data.requestIdentity!=='string'||!data.requestIdentity)return json({detail:'Missing mock request identity'},400)
      const all=list();let item=all.find(s=>s.creation===data.requestIdentity)
      if(!item){item={key:'geo-general-'+(all.length+1),title:data.label||'通用对话（模拟）',source:'web',createdAt:Date.now(),updatedAt:Date.now(),messages:[],creation:data.requestIdentity};all.push(item);save('general-sessions',all)}
      return json({ok:true,sessionKey:item.key,entry:{key:item.key}})
    }
    if(path==='/api/send-stream'){
      const all=list(),item=all.find(s=>s.key===data.sessionKey)
      if(!item||typeof data.message!=='string'||!data.requestIdentity)return json({detail:'Invalid mock conversation'},400)
      if(!item.messages.some(m=>m.metadata?.durable_request_id===data.requestIdentity)){
        const text=data.message
        const relevant=/AI|GEO|品牌|曝光|可见度/i.test(text)
        item.messages.push({id:item.messages.length+1,role:'user',content:text,metadata:{durable_request_id:data.requestIdentity}})
        item.messages.push({id:item.messages.length+1,role:'assistant',content:relevant?'【模拟回复】我理解你希望了解品牌在 AI 回答里的曝光、表述准确性与引用来源。可从顶部「应用」→「GEO 品牌优化」进入工作台；在那里使用侧栏对话接续本意图，并检查项目范围。尚未采集真实数据。':'【模拟回复】已记录此通用意图，仅在当前模拟对话内保留。不会自动带入 GEO 项目。'})
        item.updatedAt=Date.now();if(item.messages.length===2)item.title=text.slice(0,44)
        save('general-sessions',all)
      }
      return new Response('event: done\ndata: {"state":"complete"}\n\n',{headers:{'Content-Type':'text/event-stream'}})
    }
  }
  return json({detail:'preview only; no external side effects'},403)
}

