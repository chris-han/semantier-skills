"""Build the independently versioned renderer using the pinned Workspace toolchain."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
workspace = root.parent / "hermes-workspace"
app = root / "plugins/geo_journey"
compiler = workspace / "node_modules/.pnpm/esbuild@0.28.2/node_modules/esbuild/bin/esbuild"
with tempfile.TemporaryDirectory() as temp:
    out = Path(temp) / "plugin.js"
    subprocess.run([compiler, app / "desktop/entry.jsx", "--bundle", "--format=esm",
                    "--platform=browser", "--jsx=automatic", "--external:react",
                    "--external:@hermes/plugin-sdk", "--minify", "--alias:@=./src",
                    "--outfile=" + str(out)], cwd=workspace, check=True)
    # The existing Asimov selectors are also included in the shared host.
    data = out.read_bytes()
    (app / "desktop/plugin.js").write_bytes(data)
    manifest = app / "plugin.yaml"
    manifest.write_text(re.sub("  sha256: .*", "  sha256: " + sha256(data).hexdigest(),
                              manifest.read_text(encoding="utf-8")), encoding="utf-8")
