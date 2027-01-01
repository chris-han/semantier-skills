"""Check the first and current native Next-Prompt packages against the Agent catalog owner.

Run with the repository's existing Python; SEMANTIER_NATIVE_CATALOG_SOURCE
may point to the exact Agent checkpoint when Skills lives in isolation.
Set SEMANTIER_NATIVE_CATALOG_LIVE=1 only for an explicitly requested live
public catalog read of the first release. The private row is always checked offline.
The first-release regression needs the original package and catalog Git objects locally.
No install, model or account mutation.
"""
from __future__ import annotations

import importlib.util
import io
import os
import shutil
import subprocess
import tempfile
import zipfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIN = "b13c3862035d60bb7b5291ee261f76c35a47f796"
CONTENT_HASH = "sha256:0d7786be2afbf79a444e9232a9bdcf8720bc6c92e80a13666f061db051469294"
FIRST_CATALOG = "b158276fd59f9fc79b22868549206df99164bcbb"
CURRENT_PIN = "fdb850af169557b5480b105a3bbca9af52ec6017"
CURRENT_HASH = "sha256:43f43fa36c58de1fe1e85826c3d7f9f7b65a58e930cee7cef61ecac14b3dc6ef"
NAME = "context_aware_next_prompt"
IDENTIFIER = "chris-han/semantier-skills#plugins/" + NAME


class NativeNextPromptRelease(unittest.TestCase):
    def test_exact_catalog_selection_and_tree(self):
        # The original catalog was committed immediately after the package it pins.
        git = ["git", "--no-lazy-fetch", "--no-replace-objects", "-C", str(ROOT)]
        document = subprocess.check_output([*git, "show", FIRST_CATALOG + ":marketplace/index.json"])
        archive = subprocess.check_output([*git, "archive", "--format=zip", PIN, "plugins/" + NAME])
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(io.BytesIO(archive)) as first:
            first.extractall(tmp)
            self._check_release(document, Path(tmp) / "plugins" / NAME, PIN, CONTENT_HASH,
                                live=os.environ.get("SEMANTIER_NATIVE_CATALOG_LIVE") == "1")

    def test_current_catalog_selection_and_tree(self):
        document = (ROOT / "marketplace" / "index.json").read_bytes()
        self._check_release(document, ROOT / "plugins" / NAME, CURRENT_PIN, CURRENT_HASH)

    def _check_release(self, document, package, pin, content_hash, *, live=False):
        source = Path(os.environ.get("SEMANTIER_NATIVE_CATALOG_SOURCE",
            str(ROOT.parent / "hermes-agent" / "hermes_cli" / "semantier_plugin_catalog.py")))
        spec = importlib.util.spec_from_file_location("exact_native_catalog", source)
        catalog = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(catalog)
        if not live:
            catalog.urlopen = lambda *args, **kwargs: io.BytesIO(document)
        row = catalog.load_semantier_plugin_catalog()[NAME]
        release = row["release"]
        self.assertEqual(row["provider"], "semantier")
        self.assertEqual(row["sha"], pin)
        self.assertEqual(release["content_hash"], content_hash)
        self.assertEqual(release["version"], "0.1.0")
        self.assertEqual(catalog.resolve_selected_release(release, IDENTIFIER, pin), release)
        with self.assertRaises(ValueError):
            catalog.resolve_selected_release(release, IDENTIFIER, "0" * 40)
        with self.assertRaises(ValueError):
            catalog.resolve_selected_release({**release, "content_hash": "sha256:" + "0" * 64}, IDENTIFIER, pin)
        with self.assertRaises(ValueError):
            catalog.resolve_selected_release(release, "other/repo#plugins/" + NAME, pin)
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
