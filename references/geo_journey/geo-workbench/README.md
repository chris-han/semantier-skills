# GEO · shared renderer review

This review route mounts Workspace's DesktopRendererRoute with a preview-only application entry at /desktop/geo. The offline entry installs the shared preview sandbox before the application and supplies two synthetic cases. No production case provider is connected. The production host has no static GEO registration. Actual access requires a qualified Marketplace contribution and current Workspace authority.

## Run from hermes-workspace

Use Runtime's matching Agent and Workspace dependency trees, Python with python-docx, and a local Chromium executable.

```sh
node_modules/.bin/tsc -p previews/geo-workbench
node_modules/.bin/vitest run src/screens/geo src/components/workspace-task-panes.test.tsx src/lib/product-navigation.test.ts
NODE_OPTIONS=--max-old-space-size=10400 node_modules/.bin/vite build --config previews/geo-workbench/vite.config.ts
python3 -m http.server 3000 --bind 127.0.0.1 --directory dist/geo-workbench-preview
```

Open http://127.0.0.1:3000/desktop/geo/ and choose the bottom VIEW control. On narrow screens use the top-left sidebar toggle to dismiss the materials drawer. Use ?lang=en for English. The existing theme button switches appearance. Use the application menu to find GEO. This offline bundle supports the GEO route only.

In another terminal run `CHROMIUM=/usr/bin/chromium node previews/geo-workbench/verify.mjs`. Optional GEO_SUITE values are zh, en, workflow and return. Screenshots default to dist/geo-shots.

## What to try

- Open the launch discrepancy. Inspect the highlighted answer against the guide. Choose Browser explicitly and change VIEW to verify the override.
- In Decision, compare taking no action with correcting the old guide. Only the correction exposes three channel drafts. Open a draft, switch documents under Files, then return via the back button. In Reassessment inspect the matched denominator and missing intervention receipt.
- Switch between cases A and B and return to the selected sample. Use ?scenario=late for delayed A, ?scenario=stale for incorrect coordinates, ?scenario=denied for access failure and ?scenario=empty for unavailable metrics.
- The case selector is a fixture input. The global project directory has no signed owner in this review. Actions affect in-memory review state only. Document bytes are synthetic. There is no verified publication, collection, scheduling, durable acceptance, model call or external operation.
