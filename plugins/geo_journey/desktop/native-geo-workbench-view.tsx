import { type ContextType, useMemo } from 'react'
import { WorkspaceArtifactRequestContext } from '@/components/workspace-artifacts/workspace-artifact-request-context'
import {
  WorkspaceDesktopPanes,
  withWorkspaceRailContents,
} from '@/components/workspace-task-panes'
import { WorkspaceTaskRailHost } from '@/components/workspace-presentation-slots'
import type { WorkspaceArtifactRequest } from '@/lib/workspace-artifact-api'
import { GeoWorkbench } from './screens/geo/geo-workbench'

export function NativeGeoWorkbenchView({
  panes,
  request,
  signedScope,
}: {
  panes: NonNullable<ContextType<typeof WorkspaceDesktopPanes>>
  request: WorkspaceArtifactRequest
  signedScope: string
}) {
  const canonical = useMemo(() => withWorkspaceRailContents(panes), [panes])
  return (
    <WorkspaceDesktopPanes.Provider value={canonical}>
      <WorkspaceTaskRailHost.Provider value={canonical.Rail}>
        <WorkspaceArtifactRequestContext.Provider value={request}>
          <GeoWorkbench signedScope={signedScope} />
        </WorkspaceArtifactRequestContext.Provider>
      </WorkspaceTaskRailHost.Provider>
    </WorkspaceDesktopPanes.Provider>
  )
}
