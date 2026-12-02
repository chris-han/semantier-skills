from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace


PLUGIN = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("skillopt_sleep_plugin_tools", PLUGIN / "tools.py")
tools = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(tools)


def _inputs(tmp_path: Path):
    skill = tmp_path / "demo" / "SKILL.md"
    skill.parent.mkdir()
    skill.write_text("---\nname: demo\ndescription: Use when formatting a result.\n---\n\nFormat the result.\n")
    tasks = tmp_path / "tasks.json"
    tasks.write_text(json.dumps({
        "format": "skillopt_sleep.tasks.v1",
        "reviewed": True,
        "tasks": [
            {"id": "train", "project": "demo", "intent": "format", "split": "train"},
            {"id": "val", "project": "demo", "intent": "format", "split": "val"},
        ],
    }))
    return skill, tasks


def _accepted_run(monkeypatch, tmp_path: Path, candidate: str):
    staging = tmp_path / "staging"
    staging.mkdir()
    candidate_path = staging / "proposed_SKILL.demo.md"
    candidate_path.write_text(candidate)
    (staging / "manifest.json").write_text(json.dumps({
        "skills": [{"skill_name": "demo", "proposed_file": candidate_path.name}]
    }))

    def run(command, **kwargs):
        assert tools.SKILLOPT_REVISION in command[4]
        assert command[5:7] == ["skillopt-sleep", "run"]
        payload = {
            "accepted": True, "baseline": 0.5, "candidate": 1.0,
            "gate_action": "accept", "gate_trials": [{"task_id": "val", "baseline": 0, "candidate": 1}],
            "n_tasks": 2, "staging_dir": str(staging),
        }
        return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(tools.subprocess, "run", run)


def test_procedural_candidate_uses_native_pending_gate(monkeypatch, tmp_path):
    skill, tasks = _inputs(tmp_path)
    candidate = skill.read_text() + "\nUse a stable heading order.\n"
    _accepted_run(monkeypatch, tmp_path, candidate)
    monkeypatch.setattr(tools, "_classify", lambda _: "procedural_only")
    monkeypatch.setattr(tools, "_stage_native", lambda name, text, request: {
        "success": True, "staged": True, "pending_id": "pending-1"
    })
    result = json.loads(tools.skillopt_sleep_optimize(
        "demo", str(skill), str(tasks), "req-1", model="model-a"
    ))
    assert result["disposition"] == "PROCEDURAL_CANDIDATE_STAGED"
    assert result["pending"]["pending_id"] == "pending-1"
    assert result["evidence"]["source_revision"] == tools.SKILLOPT_REVISION
    assert result["evidence"]["candidate_hash"] == "sha256:" + hashlib.sha256(candidate.encode()).hexdigest()


def test_closed_mode_blocks_semantic_candidate(monkeypatch, tmp_path):
    skill, tasks = _inputs(tmp_path)
    _accepted_run(monkeypatch, tmp_path, skill.read_text() + "\nTax law means approval is mandatory.\n")
    monkeypatch.setattr(tools, "_classify", lambda _: "semantic_bearing")
    monkeypatch.setattr(tools, "_stage_native", lambda *args: (_ for _ in ()).throw(AssertionError()))
    result = json.loads(tools.skillopt_sleep_optimize("demo", str(skill), str(tasks), "req-2"))
    assert result["disposition"] == "SEMANTIC_BLOCKED"
    assert result["admission_request"] is None


def test_open_mode_emits_unadmitted_request_without_staging(monkeypatch, tmp_path):
    skill, tasks = _inputs(tmp_path)
    _accepted_run(monkeypatch, tmp_path, skill.read_text() + "\nCompliance policy means approval is mandatory.\n")
    monkeypatch.setattr(tools, "_classify", lambda _: "semantic_bearing")
    monkeypatch.setattr(tools, "_stage_native", lambda *args: (_ for _ in ()).throw(AssertionError()))
    result = json.loads(tools.skillopt_sleep_optimize(
        "demo", str(skill), str(tasks), "req-3", mode="open_discovery"
    ))
    assert result["disposition"] == "SEMANTIC_ADMISSION_REQUIRED"
    assert result["admission_request"]["status"] == "UNADMITTED"


def test_no_improvement_is_terminal(monkeypatch, tmp_path):
    skill, tasks = _inputs(tmp_path)
    monkeypatch.setattr(tools.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(
        returncode=0,
        stdout=json.dumps({"accepted": False, "baseline": 1.0, "candidate": 1.0,
                           "gate_action": "reject", "gate_trials": [], "n_tasks": 2}),
        stderr="",
    ))
    result = json.loads(tools.skillopt_sleep_optimize("demo", str(skill), str(tasks), "req-4"))
    assert result["disposition"] == "NO_IMPROVEMENT"


def test_real_backend_requires_reviewed_held_out_tasks(tmp_path):
    skill, tasks = _inputs(tmp_path)
    payload = json.loads(tasks.read_text())
    payload["reviewed"] = False
    tasks.write_text(json.dumps(payload))
    result = json.loads(tools.skillopt_sleep_optimize("demo", str(skill), str(tasks), "req-5"))
    assert result == {"error": "SKILLOPT_TASK_REVIEW_REQUIRED", "ok": False}
