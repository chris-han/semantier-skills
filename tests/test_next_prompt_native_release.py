"""Check the first native Next-Prompt release against the actual Agent catalog owner.

Run with the repository's existing Python; SEMANTIER_NATIVE_CATALOG_SOURCE
may point to the exact Agent checkpoint when Skills lives in isolation.
Set SEMANTIER_NATIVE_CATALOG_LIVE=1 only for an explicitly requested live
public catalog read. No install, model or account mutation.
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIN = "b13c3862035d60bb7b5291ee261f76c35a47f796"
CONTENT_HASH = "sha256:0d7786be2afbf79a444e9232a9bdcf8720bc6c92e80a13666f061db051469294"
NAME = "context_aware_next_prompt"
IDENTIFIER = "chris-han/semantier-skills#plugins/" + NAME


class NativeNextPromptRelease(unittest.TestCase):
    def test_exact_catalog_selection_and_tree(self):
        source = Path(os.environ.get("SEMANTIER_NATIVE_CATALOG_SOURCE",
            str(ROOT.parent / "hermes-agent" / "hermes_cli" / "semantier_plugin_catalog.py")))
        spec = importlib.util.spec_from_file_location("exact_native_catalog", source)
        catalog = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(catalog)
        if os.environ.get("SEMANTIER_NATIVE_CATALOG_LIVE") != "1":
            document = (ROOT / "marketplace" / "index.json").read_bytes()
            catalog.urlopen = lambda *args, **kwargs: io.BytesIO(document)
        row = catalog.load_semantier_plugin_catalog()[NAME]
        release = row["release"]
        self.assertEqual(row["provider"], "semantier")
        self.assertEqual(row["sha"], PIN)
        self.assertEqual(release["content_hash"], CONTENT_HASH)
        self.assertEqual(release["version"], "0.1.0")
        self.assertEqual(catalog.resolve_selected_release(release, IDENTIFIER, PIN), release)
        with self.assertRaises(ValueError):
            catalog.resolve_selected_release(release, IDENTIFIER, "0" * 40)
        with self.assertRaises(ValueError):
            catalog.resolve_selected_release({**release, "content_hash": "sha256:" + "0" * 64}, IDENTIFIER, PIN)
        with self.assertRaises(ValueError):
            catalog.resolve_selected_release(release, "other/repo#plugins/" + NAME, PIN)
        package = ROOT / "plugins" / NAME
        manifest = {"name": NAME, "version": "0.1.0"}
        catalog.verify_release_tree(release, manifest, package)
        with self.assertRaises(ValueError):
            catalog.verify_release_tree(release, {**manifest, "version": "9.9.9"}, package)
        with tempfile.TemporaryDirectory() as tmp:
            modified = Path(tmp) / "package"
            shutil.copytree(package, modified)
            prompt = modified / "prompt.md"
            prompt.write_bytes(prompt.read_bytes() + b" ")
            with self.assertRaises(ValueError):
                catalog.verify_release_tree(release, manifest, modified)


if __name__ == "__main__":
    unittest.main()
