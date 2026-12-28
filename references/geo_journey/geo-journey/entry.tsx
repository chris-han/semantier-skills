import './chat-sandbox'
import '@/styles.css'
import './geo.css'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider,createMemoryHistory,createRootRoute,createRoute,createRouter } from '@tanstack/react-router'
import { getTheme,setTheme } from '@/lib/theme'
import { syncLocaleFromSettings } from '@/lib/i18n'
import { DesktopRendererRoute,type OfflineWorkspace } from '@/routes/-desktop-renderer-route'
import { PreviewSidebarTitle } from '../shared/sidebar'
import { createRoot } from 'react-dom/client'
import { offlineOperations } from './simulation'
import { GeoJourney } from './journey'

setTheme(getTheme())
localStorage.setItem('hermes.workspace.display.language:'+JSON.stringify([location.origin,'preview','demo','demo-org']),'zh')
syncLocaleFromSettings('zh')
const path='/desktop/geo-journey'
const offline:OfflineWorkspace={
  operations:offlineOperations,
  sidebarTitle:PreviewSidebarTitle,
  applications:[{path:'/geo-journey',label:'GEO 品牌优化',codicon:'graph',View:GeoJourney}],
}
if(!location.pathname.startsWith('/desktop/'))history.replaceState(null,'',path+location.search)
const root=createRootRoute()
const view=createRoute({getParentRoute:()=>root,path,component:()=> <DesktopRendererRoute offline={offline}/>})
const router=createRouter({routeTree:root.addChildren([view]),history:createMemoryHistory({initialEntries:[path]})})
const client=new QueryClient({defaultOptions:{queries:{retry:false,refetchOnWindowFocus:false}}})
createRoot(document.getElementById('root')!).render(<QueryClientProvider client={client}><RouterProvider router={router}/></QueryClientProvider>)
