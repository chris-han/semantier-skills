import '../shared/sandbox'
import '@/styles.css'
import { GeoWorkbench } from '@/screens/geo/geo-workbench'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  RouterProvider,
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
} from '@tanstack/react-router'
import {
  DesktopRendererRoute,
  type OfflineWorkspace,
} from '@/routes/-desktop-renderer-route'
import { getTheme, setTheme } from '@/lib/theme'
import { syncLocaleFromSettings } from '@/lib/i18n'
import { useSettingsStore } from '@/hooks/use-settings'
import { bindFixtureDocuments, makeGeoFixture } from './service'

bindFixtureDocuments()
const params = new URLSearchParams(location.search)
const locale = params.get('lang') === 'en' ? 'en' : 'zh'
localStorage.setItem(
  'hermes.workspace.display.language:' +
    JSON.stringify([location.origin, 'preview', 'demo', 'demo-org']),
  locale,
)
syncLocaleFromSettings(locale)
setTheme(getTheme())
useSettingsStore.setState((state) => ({
  settings: { ...state.settings, locale },
}))
const fixture = makeGeoFixture(locale, params.get('scenario'))
const offline: OfflineWorkspace = {
  operations: () =>
    import('@/screens/operations-workbench/operations-preview-fixture'),
  applications: [
    {
      path: '/geo',
      label: locale === 'zh' ? 'GEO 品牌优化' : 'GEO Brand Optimization',
      codicon: 'globe',
      View: () => <GeoWorkbench port={fixture} />,
    },
  ],
}
const path = '/desktop/geo'
if (location.pathname === '/' || location.pathname === path + '/')
  history.replaceState(null, '', path + location.search)
const root = createRootRoute()
const view = createRoute({
  getParentRoute: () => root,
  path,
  component: () => <DesktopRendererRoute offline={offline} />,
})
const router = createRouter({
  routeTree: root.addChildren([view]),
  history: createMemoryHistory({ initialEntries: [path] }),
})
const client = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
})
createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={client}>
    <RouterProvider router={router} />
  </QueryClientProvider>,
)
