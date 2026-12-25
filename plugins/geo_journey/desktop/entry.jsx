import { getTaskPanes, ROUTES_AREA } from '@hermes/plugin-sdk'
import { NativeGeoWorkbenchView } from '../../../../hermes-workspace/src/routes/-native-geo-workbench-view'

export default {
  id: 'geo_journey',
  name: 'GEO Brand Optimization',
  register(ctx) {
    const panes = getTaskPanes()
    const project = ctx.project
    if (!panes || !project) throw Error('Signed project host unavailable')
    ctx.register({
      id: 'workbench',
      area: ROUTES_AREA,
      data: { path: '/geo' },
      render: () => (
        <NativeGeoWorkbenchView panes={panes} signedScope={project.signedScope} request={project.request} />
      ),
    })
  },
}
