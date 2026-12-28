// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import {
  createWorkspaceTaskPanes,
  WorkspaceDesktopPanes,
} from '@/components/workspace-task-panes'
import { GeoWorkbench } from './geo-workbench'
import { makeGeoFixture } from '../../../previews/geo-workbench/service'

afterEach(cleanup)

it('does not read another project or offer sample controls on an unbound product route', () => {
  const host = createWorkspaceTaskPanes()
  const read = vi.fn()
  const port = { ...makeGeoFixture('zh', null), synthetic: false, read }
  render(
    <WorkspaceDesktopPanes.Provider value={host}>
      <GeoWorkbench port={port} />
    </WorkspaceDesktopPanes.Provider>,
  )
  expect(read).not.toHaveBeenCalled()
  expect(screen.queryByTestId('geo-workbench')).toBeNull()
  expect(screen.getByRole('status').textContent).toMatch(
    /未启动采集|has not started/,
  )
})

it.each(['id', 'task', 'project', 'version'])(
  'rejects a mismatched %s returned from the service',
  async (key) => {
    const host = createWorkspaceTaskPanes()
    const source = makeGeoFixture('zh', null)
    const data = await source.read('B', new AbortController().signal)
    const read = vi.fn(async () => ({
      ...data,
      ...source.cases[0],
      [key]: data[key as keyof typeof data],
    }))
    render(
      <WorkspaceDesktopPanes.Provider value={host}>
        <GeoWorkbench port={{ ...source, read }} />
      </WorkspaceDesktopPanes.Provider>,
    )
    await waitFor(() =>
      expect(screen.getByRole('status').textContent).toMatch(
        /未启动采集|has not started/,
      ),
    )
    expect(read).toHaveBeenCalledOnce()
    expect(screen.queryByTestId('geo-workbench')).toBeNull()
  },
)
