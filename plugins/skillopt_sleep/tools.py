"""Native Hermes adapter for the exact pinned Microsoft SkillOpt-Sleep CLI."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any


SKILLOPT_REVISION = "9a4b84873939f1ccbbc90471b37b53861077d81f"
SKILLOPT_SOURCE = f"git+https://github.com/microsoft/SkillOpt.git@{SKILLOPT_REVISION}"
_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def _result(**values: Any) -> str:
    return json.dumps(values, ensure_ascii=False, sort_keys=True)


def _under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _load_tasks(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("format") != "skillopt_sleep.tasks.v1":
        raise ValueError("SKILLOPT_TASK_FORMAT_REQUIRED")
    if payload.get("reviewed") is not True:
        raise ValueError("SKILLOPT_TASK_REVIEW_REQUIRED")
    tasks = payload.get("tasks")
    if not isinstance(tasks, list) or len(tasks) < 2:
        raise ValueError("SKILLOPT_MATCHED_TASKS_REQUIRED")
    if not any(row.get("split") in {"val", "test"} for row in tasks if isinstance(row, dict)):
        raise ValueError("SKILLOPT_HELD_OUT_TASKS_REQUIRED")
    return payload


def _classify(content: str) -> str:
    # Semantier owns this routing rule. Absence is fail-closed, never a reason to
    # let an optimizer-created candidate bypass semantic admission.
    try:
        from plugins.semantier_routing_guard import classify_skill_candidate
    except ImportError:
        try:
            from src.plugins.semantier_routing_guard import classify_skill_candidate
        except ImportError:
            return "unknown"
    return str(classify_skill_candidate(content))


def _candidate_path(staging_dir: Path, skill_name: str) -> Path:
    manifest_path = staging_dir / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        rows = manifest.get("skills", []) if isinstance(manifest, dict) else []
        for row in rows:
            if isinstance(row, dict) and row.get("skill_name") == skill_name:
                candidate = staging_dir / str(row.get("proposed_file") or "")
                if candidate.is_file() and _under(candidate, staging_dir):
                    return candidate
    legacy = staging_dir / f"proposed_SKILL.{skill_name}.md"
    if legacy.is_file():
        return legacy
    fallback = staging_dir / "proposed_SKILL.md"
    if fallback.is_file():
        return fallback
    raise ValueError("SKILLOPT_CANDIDATE_NOT_FOUND")


def _stage_native(skill_name: str, candidate: str, request_id: str) -> dict[str, Any]:
    from tools.skill_manager_tool import skill_manage

    raw = skill_manage(
        action="edit",
        name=skill_name,
        content=candidate,
        task_id=f"skillopt:{request_id}",
    )
    result = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(result, dict) or not result.get("success") or not result.get("staged"):
        raise ValueError("SKILLOPT_NATIVE_STAGE_FAILED: " + str(result))
    return result


def skillopt_sleep_optimize(
    skill_name: str,
    skill_path: str,
    tasks_file: str,
    request_id: str,
    mode: str = "closed_semantic",
    model: str = "",
    max_tasks: int = 6,
) -> str:
    """Run the upstream optimizer once; never adopt or activate its output."""
    if not _NAME.fullmatch(skill_name or ""):
        return _result(ok=False, error="INVALID_SKILL_NAME")
    if mode not in {"closed_semantic", "open_discovery"}:
        return _result(ok=False, error="INVALID_LEARNING_MODE")
    source = Path(skill_path).expanduser().resolve()
    tasks = Path(tasks_file).expanduser().resolve()
    if source.name != "SKILL.md" or not source.is_file() or not tasks.is_file():
        return _result(ok=False, error="SKILLOPT_INPUT_NOT_FOUND")
    try:
        task_payload = _load_tasks(tasks)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return _result(ok=False, error=str(exc))
    baseline = source.read_text(encoding="utf-8-sig")
    baseline_hash = "sha256:" + hashlib.sha256(baseline.encode()).hexdigest()

    with tempfile.TemporaryDirectory(prefix="semantier-skillopt-") as raw_tmp:
        project = Path(raw_tmp)
        target = project / skill_name / "SKILL.md"
        target.parent.mkdir(parents=True)
        target.write_text(baseline, encoding="utf-8")
        frozen_tasks = project / "tasks.json"
        frozen = dict(task_payload)
        frozen["target_skill_path"] = str(target)
        frozen_tasks.write_text(json.dumps(frozen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        command = [
            os.environ.get("SEMANTIER_UV_BIN", "uv"), "tool", "run", "--from", SKILLOPT_SOURCE,
            "skillopt-sleep", "run", "--project", str(project), "--tasks-file", str(frozen_tasks),
            "--target-skill-path", str(target), "--backend", "azure_openai",
            "--max-tasks", str(max(2, min(int(max_tasks), 20))), "--json",
        ]
        if model:
            command.extend(["--model", model])
        try:
            completed = subprocess.run(command, text=True, capture_output=True, timeout=1800, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return _result(ok=False, error="SKILLOPT_EXECUTION_FAILED", detail=type(exc).__name__)
        try:
            report = json.loads(completed.stdout)
        except json.JSONDecodeError:
            return _result(ok=False, error="SKILLOPT_INVALID_REPORT", returncode=completed.returncode)
        if completed.returncode or not isinstance(report, dict):
            return _result(ok=False, error="SKILLOPT_RUN_FAILED", report=report)
        evidence = {
            "source_revision": SKILLOPT_REVISION,
            "baseline_hash": baseline_hash,
            "tasks_hash": "sha256:" + hashlib.sha256(frozen_tasks.read_bytes()).hexdigest(),
            "baseline": report.get("baseline"),
            "candidate": report.get("candidate"),
            "accepted": bool(report.get("accepted")),
            "gate_action": report.get("gate_action"),
            "gate_trials": report.get("gate_trials", []),
            "n_tasks": report.get("n_tasks"),
            "model": model,
        }
        if not report.get("accepted") or not report.get("staging_dir"):
            return _result(ok=True, disposition="NO_IMPROVEMENT", evidence=evidence)
        try:
            candidate = _candidate_path(Path(str(report["staging_dir"])), skill_name).read_text(encoding="utf-8")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            return _result(ok=False, error=str(exc), evidence=evidence)
        candidate_hash = "sha256:" + hashlib.sha256(candidate.encode()).hexdigest()
        classification = _classify(candidate)
        evidence["candidate_hash"] = candidate_hash
        evidence["classification"] = classification
        if classification != "procedural_only":
            discovery = {
                "schema_version": "semantier.semantic_admission_request.v1",
                "status": "UNADMITTED",
                "request_id": request_id,
                "candidate_hash": candidate_hash,
                "source_revision": SKILLOPT_REVISION,
                "evidence": evidence,
            }
            return _result(
                ok=True,
                disposition=("SEMANTIC_BLOCKED" if mode == "closed_semantic" else "SEMANTIC_ADMISSION_REQUIRED"),
                evidence=evidence,
                admission_request=(discovery if mode == "open_discovery" else None),
            )
        try:
            pending = _stage_native(skill_name, candidate, request_id)
        except (ImportError, ValueError, json.JSONDecodeError) as exc:
            return _result(ok=False, error=str(exc), evidence=evidence)
        return _result(ok=True, disposition="PROCEDURAL_CANDIDATE_STAGED", evidence=evidence, pending=pending)

