import { getTaskPanes, ROUTES_AREA } from '@hermes/plugin-sdk'
import { NativeGeoWorkbenchView } from '../../../../hermes-workspace/src/routes/-native-geo-workbench-view'

export default {
  id: 'geo_journey',
  name: 'GEO Brand Optimization',
  register(ctx) {
    const panes = getTaskPanes()
    const project = ctx.project
    if (!project || typeof project.request !== "function" || !project.signedScope ||
        !panes || ["Rail", "Files", "Inspector", "getHostedProject", "captureHostedProject",
          "subscribeHostedProject"].some(key => typeof panes[key] !== "function")) {
      throw Error("Signed project host unavailable")
    }
    let active = true
    ctx.onDispose(() => { active = false })
    async function request(...args) {
      if (!active) throw Error("Application retired")
      const result = await project.request(...args)
      if (!active) throw Error("Application retired")
      return result
    }
    ctx.register({
      id: 'workbench',
      area: ROUTES_AREA,
      data: { path: '/geo' },
      render: () => active && (
        <NativeGeoWorkbenchView panes={panes} signedScope={project.signedScope} request={request} />
      ),
    })
  },
}
