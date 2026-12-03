import hashlib
import importlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins"))
plugin = importlib.import_module("skeef")
from skeef.catalog import inspect_catalog, load_catalog
from skeef.tools import prepare_trial, inspect_artifact


def test_trial_rendering_and_reference_exclusion():
    trial = {"trial_id": "opaque", "track": "NO_EDIT", "task": "Preserve.",
             "source_spans": [{"source_id": "law", "span_id": "1", "verbatim_text": "不得修改。"}]}
    result = json.loads(prepare_trial({"trial": trial}))
    assert result["status"] == "PREPARED"
    assert "[source_id=law; span_id=1]\n不得修改。" in result["prompt"]
    assert "opaque" not in result["prompt"]
    assert result["prompt_sha256"] == hashlib.sha256(result["prompt"].encode()).hexdigest()
    assert json.loads(prepare_trial({"trial": {**trial, "reference": "secret label"}}))["status"] == "INVALID_TRIAL"


def test_artifact_observation_is_not_semantic_evaluation():
    for text, status in [("", "EMPTY"), ("候选", "NONEMPTY_TEXT_UNASSESSED"),
                         ("<｜DSML｜ calls>...", "PROTOCOL_MARKUP_PRESENT")]:
        result = json.loads(inspect_artifact({"candidate_text": text}))
        assert result["status"] == status
        assert result["semantic_assessment"] == "NOT_RUN"
        assert result["native_execution_verified"] is False
        assert result["candidate_sha256"] == hashlib.sha256(text.encode()).hexdigest()


def test_output_outside_verifier_visible_path_invalidates_comparative_claim():
    digest = hashlib.sha256("correct bytes".encode()).hexdigest()
    result = json.loads(inspect_artifact({
        "candidate_text": "correct bytes",
        "output_custody": {
            "verifier_visible": False,
            "expected_sha256": digest,
            "observed_sha256": digest,
        },
    }))
    assert result["status"] == "NONEMPTY_TEXT_UNASSESSED"
    assert result["V1_APPARATUS"] == "APPARATUS_INVALID"
    assert result["comparative_claim_valid"] is False


def test_registration():
    class Context:
        def __init__(self):
            self.tools = {}
            self.skills = {}
            self.commands = {}
        def register_cli_command(self, **kw):
            self.commands[kw["name"]] = kw
        def register_tool(self, **kw):
            self.tools[kw["name"]] = kw
        def register_skill(self, **kw):
            self.skills[kw["name"]] = kw
    c = Context()
    plugin.register(c)
    assert set(c.tools) == {
        "skeef_catalog", "skeef_dataset", "skeef_prepare_trial", "skeef_inspect_artifact",
        "skfef_dataset", "skfef_prepare_trial", "skfef_inspect_artifact",
    }
    assert all(t["toolset"] == "skeef" for t in c.tools.values())
    assert c.skills["skeef"]["path"].is_file()
    assert set(c.commands) == {"skeef", "skfef"}


def test_catalog_exposes_four_groups_and_historical_identity():
    catalog = load_catalog()
    assert {row["group"] for row in catalog["entries"]} == {
        "tender-law", "skillflow", "workflow-rsi", "action-knowledge"
    }
    historical = json.loads(inspect_catalog({"action": "show", "id": "skfef-tender-law@1.0.0"}))
    assert historical["status"] == "FOUND"
    assert historical["entry"]["archive"]["sha256"] == (
        "c5856ddd13384cfe5d6b7d319fa1f69860ae595051d13f865951e870d27fd8e8"
    )
    active = json.loads(inspect_catalog({
        "action": "show", "id": "skeef-agentic-graphrag-comparative-mvl-v1"
    }))["entry"]
    assert active["supported_actions"] == ["discover"]

def test_invalid_download_leaves_no_installed_dataset(tmp_path):
    import pytest
    from skeef import datasets

    entry = datasets._catalog()[0]
    archive = tmp_path / "bad.zip"
    archive.write_bytes(b"not the archive")
    root = tmp_path / entry["id"] / entry["version"]
    with pytest.raises(ValueError, match="ZIP size or SHA-256 mismatch"):
        datasets._install(entry, root, archive)
    assert not root.exists()


def test_dataset_version_does_not_set_global_cli_version():
    from argparse import ArgumentParser
    from skeef import datasets

    parser = ArgumentParser()
    parser.add_argument("--version", action="store_true")
    command = parser.add_subparsers(required=True).add_parser("skfef")
    datasets.setup_legacy_cli(command)
    args = parser.parse_args(["skfef", "install", "skfef-tender-law", "1.0.0"])
    assert args.dataset_version == "1.0.0"
    assert args.version is False
