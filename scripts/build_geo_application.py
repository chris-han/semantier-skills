"""Build the independently versioned renderer using the pinned Workspace toolchain."""
from hashlib import sha256
from pathlib import Path
import re
import os
import sys
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
workspace = root.parent / "hermes-workspace"
app = root / "plugins/geo_journey"
# Use the same locked compiler on the selected platform; never rebuild Desktop.
version = "0.28.2"
if sys.platform == "win32":
    compiler = workspace / "node_modules/.pnpm" / f"@esbuild+win32-x64@{version}" / "node_modules/@esbuild/win32-x64/esbuild.exe"
else:
    compiler = workspace / "node_modules/.pnpm" / f"esbuild@{version}" / "node_modules/esbuild/bin/esbuild"
if os.environ.get("SEMANTIER_GEO_ESBUILD"):
    compiler = Path(os.environ["SEMANTIER_GEO_ESBUILD"])
if subprocess.check_output([str(compiler), "--version"], text=True).strip() != version:
    raise SystemExit("GEO application requires the locked esbuild version")
# The application owns its source. Only generic Workspace dependencies are
# resolved through the existing pinned toolchain.
env = {**os.environ, "NODE_PATH": os.environ.get("SEMANTIER_GEO_NODE_MODULES", str(workspace / "node_modules"))}
with tempfile.TemporaryDirectory() as temp:
    out = Path(temp) / "plugin.js"
    subprocess.run([compiler, app / "desktop/entry.jsx", "--bundle", "--format=esm",
                    "--platform=browser", "--jsx=automatic", "--external:react",
                    "--external:@hermes/plugin-sdk", "--minify", "--alias:@=./src",
                    "--outfile=" + str(out)], cwd=workspace, check=True, env=env)
    # The existing Asimov selectors are also included in the shared host.
    data = out.read_bytes()
    (app / "desktop/plugin.js").write_bytes(data)
    manifest = app / "plugin.yaml"
    manifest.write_text(re.sub("  sha256: .*", "  sha256: " + sha256(data).hexdigest(),
                              manifest.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
