"""Signed Workspace browser artifact handoff. No collection or business admission."""

from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime, timedelta
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
from urllib.parse import urlsplit

from agents.auth_session import RequestContext
from agents.webapi.session_routes import _resolve_workspace_runtime_session_id
from agents.workspace_session_logs import (
    append_workspace_session_trajectory,
    list_workspace_session_trajectory,
)
from runtime_paths import workspace_session_root
from storage.workspace_artifact_blob_store import WorkspaceArtifactBlobStore


def _scope(actor: RequestContext, session: str) -> dict:
    if not (
        actor.authenticated
        and actor.membership_status == "active"
        and actor.organization_id
        and actor.user_id
        and actor.workspace_id
        and actor.session_token_hash
        and session
        and _resolve_workspace_runtime_session_id(actor, session) == session
    ):
        raise PermissionError("Signed Workspace session required")
    return {
        "session_id": session,
        "workspace_id": actor.workspace_id,
        "organization_id": actor.organization_id,
        "user_id": actor.user_id,
    }


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(actor: RequestContext, session: str, request: str, name: str) -> bytes:
    """Read one receipt member without following links out of its session."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", request) or not re.fullmatch(
        r"observation(?:-\d+)?\.txt|inspection-[a-f0-9]{64}\.txt|(?:visible|inspection)-[a-f0-9]{64}\.png",
        name,
    ):
        raise ValueError("Invalid receipt member")
    root = (
        workspace_session_root(actor.workspace_id, session)
        / "artifacts"
        / "browser-workspace"
        / ("observation-" + request)
    )
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with ExitStack() as stack:
        parent = os.open(actor.workspace_root, flags | os.O_DIRECTORY)
        stack.callback(os.close, parent)
        for segment in root.relative_to(actor.workspace_root).parts:
            parent = os.open(segment, flags | os.O_DIRECTORY, dir_fd=parent)
            stack.callback(os.close, parent)
        with os.fdopen(os.open(name, flags, dir_fd=parent), "rb") as stream:
            meta = os.fstat(stream.fileno())
            if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1:
                raise ValueError("Invalid evidence file")
            return stream.read()


def _check_images(observation, inspection, read):
    from PIL import Image

    def verified(name):
        raw = read(name)
        try:
            with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
                image.verify()
            with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
                image.load()
        except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
            raise ValueError("Invalid screenshot") from exc
        return raw

    for member in observation["evidence"]:
        name = member["file"]
        raw = verified(name)
        if (
            member["bytes"] != len(raw)
            or _digest(raw) != member["sha256"]
            or name != f"visible-{_digest(raw)}.png"
        ):
            raise ValueError("Observation screenshot mismatch")
    images = [entry["image"] for entry in inspection.get("badges", [])]
    if inspection.get("image"):
        images.append(inspection["image"])
    for name in images:
        raw = verified(name)
        if name != f"inspection-{_digest(raw)}.png":
            raise ValueError("Inspection screenshot mismatch")


def _check_visible_references(item: dict, witness: dict) -> None:
    """Reject missing or mismatched public links and drawer rows on a complete claim."""
    if item["status"] != "complete":
        return
    refs = item["citations"]
    if item.get("citation_status") != ("observed" if refs else "not_exposed"):
        raise ValueError("Inconsistent citation disposition")
    inline = []
    rows = {}
    for ref in refs:
        if ref["classification"] == "inline_cited":
            # Public URLs from visible copy controls are compared with their cards,
            # independently of the ordered links rendered in the answer itself.
            if ref.get("url") and ref.get("url_origin") != "copy_link":
                inline.append(ref["url"])
        elif ref["classification"] != "listed_source":
            raise ValueError("Unresolved citations require a partial observation")
        locator = ref.get("source_locator", ref["locator"])
        if locator.startswith("panel:"):
            detail = (
                ref.get("source_url", ref["url"]),
                ref.get("source_context", ref["context"]),
                ref["title"],
                ref["marker"],
            )
            if rows.setdefault(locator, detail)[:3] != detail[:3]:
                raise ValueError("Conflicting source row")
    links, sources = witness.get("links"), witness.get("sources")
    if (
        not isinstance(links, list)
        or inline != [link["to"] for link in links]
        or not isinstance(sources, list)
        or len(rows) != len(sources)
    ):
        raise ValueError("Independent links or source count mismatch")
    for index, source in enumerate(sources):
        row = rows.get(f"panel:{index}")
        if (
            not row
            or row[0] != source["to"]
            or row[1] != source.get("context", source["label"])
            or row[2] not in source["label"]
            or (source.get("marker") and row[3] != source["marker"])
        ):
            raise ValueError("Independent source row mismatch")


def _store(actor, session, call_id, name, raw):
    # Keep image custody within generated JSON artifacts. The public upload
    # media allowlist stays unchanged. The original PNG digest is in its name.
    image = name.endswith(".png")
    if image:
        raw = json.dumps({"png": base64.b64encode(raw).decode("ascii")}).encode()
        name += ".json"
    store = WorkspaceArtifactBlobStore(ctx=actor, max_bytes=len(raw))
    expected = {"expected_hash": "sha256:" + _digest(raw), "expected_size": len(raw)}
    stage = store.stage(
        byte_stream=io.BytesIO(raw),
        original_name=name,
        declared_media_type="application/json" if image else "text/plain",
        generated_json=image,
        **expected,
    )
    ref = store.publish(stage=stage, artifact_ref=f"{session}:{call_id}:{name}")
    return dict(byte_owner_ref=ref, **expected)


def publish_observation(
    actor: RequestContext,
    session: str,
    *,
    request_id: str,
    query: str,
    platform: str,
    call: tuple[str, dict],
    inspection: tuple[str, dict],
    project_task: dict | None = None,
    scheduled_foreground: dict | None = None,
) -> dict:
    """Retain collector and independent inspection as separate, exact artifacts."""
    scope = _scope(actor, session)
    tool_id, result = call
    witness_id, witness = inspection
    if not tool_id or not witness_id or witness_id == tool_id:
        raise ValueError("Distinct tool executions required")
    name = Path(result["observation"]).name
    if (
        not re.fullmatch(r"observation(?:-\d+)?\.txt", name)
        or result["observation"] != f"observation-{request_id}/{name}"
    ):
        raise ValueError("Wrong request")
    raw = _read(actor, session, request_id, name)
    inspection_name = witness["inspection"]
    independent = _read(actor, session, request_id, inspection_name)
    if (
        result["observation_sha256"] != _digest(raw)
        or inspection_name != f"inspection-{_digest(independent)}.txt"
    ):
        raise ValueError("Tool receipt mismatch")
    item = _verify_turn(
        actor, session, request_id, query, platform, result, raw, independent
    )
    if scheduled_foreground is not None:
        if (
            item["collector_sha256"] != scheduled_foreground["collector_sha256"]
            or item["status"] != "complete"
            or item["submission"] != "confirmed"
            or item["platform"] != "doubao"
        ):
            raise ValueError("Scheduled collector changed")
        for old in list_workspace_session_trajectory(actor.hermes_home, session):
            if (
                old.get("record_type") != "browser_observation"
                or old.get("project_task") != project_task
            ):
                continue
            previous, _ = reopen_observation(actor, session, old)
            old_item = json.loads(previous)
            if item["turn_sha256"] == old_item.get("turn_sha256") or {
                tool_id,
                witness_id,
            }.intersection({old["tool_call_id"], old["inspection_call_id"]}):
                raise ValueError("Physical turn or call reused")
    if project_task is not None:
        from agents.webapi.project_folder_routes import require_project_task

        # Captured by the operator before collection. A rebind must not carry
        # prior evidence into a different project, even on the same session.
        if (
            _resolve_workspace_runtime_session_id(actor, project_task["session_ref"])
            != session
            or require_project_task(
                actor,
                project_task["logical_project_id"],
                project_task["session_ref"],
                project_task["project_binding_revision"],
            )
            != project_task
        ):
            raise PermissionError("Project task changed")
    images = {}

    def retain(name):
        data = _read(actor, session, request_id, name)
        if name not in images:
            images[name] = data
        return data

    _check_images(item, json.loads(independent), retain)
    record = dict(
        scope,
        images={
            key: _store(
                actor,
                session,
                witness_id if key.startswith("inspection-") else tool_id,
                key,
                data,
            )
            for key, data in images.items()
        },
        record_type="browser_observation",
        request_id=request_id,
        observed_at=item["observed_at"],
        tool_call_id=tool_id,
        inspection_call_id=witness_id,
        artifact=_store(actor, session, tool_id, name, raw),
        inspection=_store(actor, session, witness_id, inspection_name, independent),
    )
    if project_task is not None:
        record["project_task"] = dict(project_task)
    append_workspace_session_trajectory(
        actor.hermes_home, session_id=session, record=record, if_absent=True
    )
    return record


def reopen_observation(
    actor: RequestContext, session: str, pin: dict
) -> tuple[bytes, bytes]:
    """Cold replay uses the signed trajectory, exact original bytes and scoped image hashes."""
    scope = _scope(actor, session)
    if any(pin.get(key) != value for key, value in scope.items()):
        raise PermissionError("Foreign observation")
    if pin.get(
        "record_type"
    ) != "browser_observation" or pin not in list_workspace_session_trajectory(
        actor.hermes_home, session
    ):
        raise ValueError("Unknown observation")

    def exact(member):
        store = WorkspaceArtifactBlobStore(ctx=actor, max_bytes=member["expected_size"])
        with store.exact_get(**member) as stream:
            return stream.read()

    raw, independent = exact(pin["artifact"]), exact(pin["inspection"])
    item = json.loads(raw)
    if (
        not pin["tool_call_id"]
        or not pin["inspection_call_id"]
        or pin["tool_call_id"] == pin["inspection_call_id"]
        or pin["observed_at"] != item["observed_at"]
    ):
        raise ValueError("Observation execution mismatch")
    _verify_turn(
        actor,
        session,
        pin["request_id"],
        item["query"],
        item["platform"],
        item,
        raw,
        independent,
    )
    # Older pins are still verifiable only where their original files survive.
    if "images" not in pin:
        _check_images(
            item,
            json.loads(independent),
            lambda name: _read(actor, session, pin["request_id"], name),
        )
    else:
        seen = set()

        def retained(name):
            if name not in pin["images"]:
                raise ValueError("Missing screenshot")
            seen.add(name)
            return base64.b64decode(
                json.loads(exact(pin["images"][name]))["png"], validate=True
            )

        _check_images(item, json.loads(independent), retained)
        if seen != set(pin["images"]):
            raise ValueError("Unexpected screenshot")
    return raw, independent


def _verify_turn(actor, session, request_id, query, platform, result, raw, independent):
    item = json.loads(raw)
    if (
        item["request_id"] != request_id
        or item["query"] != query
        or item["platform"] != platform
        or item["status"] not in {"partial", "complete"}
        or result["status"] != item["status"]
        or item["submission"] not in {"confirmed", "owner_submitted"}
        or result.get("submission") != item["submission"]
        or not item["conversation"]
        or not item["assistant_turn"]
        or not item["user_turn"]
        or not re.fullmatch(r"[0-9a-f]{64}", item["collector_sha256"])
        or datetime.fromisoformat(item["observed_at"]).utcoffset() != timedelta(0)
        or item["answer_encoding"] != "utf-8-lf"
        or not item["answer"]
        or "\r" in item["answer"]
        or _digest(item["answer"].encode()) != item["answer_sha256"]
        or item["answer_sha256"] != result["answer_sha256"]
        or (item["status"] == "complete" and not item["evidence"])
    ):
        raise ValueError("Observation binding mismatch")
    check = json.loads(independent)
    endpoint = urlsplit(item["product_surface"])
    if (
        check.get("status") != "located"
        or endpoint.scheme != "https"
        or not endpoint.hostname
        or endpoint.netloc != check.get("host")
        or check.get("conversation_sha256") != _digest(item["conversation"].encode())
        or check.get("query_sha256") != _digest(query.encode())
        or check.get("hasQuery") is not True
        or "\n" + item["answer"] + "\n" not in "\n" + check.get("visible", "") + "\n"
        or (
            check.get("visibleAnswer") is not None
            and check["visibleAnswer"] != item["answer"]
        )
        or not check.get("checked_at")
        or datetime.fromisoformat(check["checked_at"]).utcoffset() != timedelta(0)
    ):
        raise ValueError("Independent inspection is not bound to the observed turn")
    hosts = {
        "doubao": "www.doubao.com",
        "kimi": "www.kimi.com",
        "deepseek": "chat.deepseek.com",
        "yuanbao": "yuanbao.tencent.com",
        "qianwen": "www.qianwen.com",
    }
    pair = (item["conversation"], item["user_turn"], item["assistant_turn"])
    if (
        endpoint.netloc != hosts.get(platform)
        or (item["submission"] == "owner_submitted" and platform != "doubao")
        or any(not part.strip() or "\n" in part or "\r" in part for part in pair)
        or not re.fullmatch(r"user:\S+", pair[1])
        or not re.fullmatch(r"assistant:\S+", pair[2])
        or any(":position-" in part for part in pair[1:])
        or item.get("turn_sha256") != _digest("\n".join(pair).encode())
        or check.get("turn_sha256") != item["turn_sha256"]
        or check.get("visibleAnswer") != item["answer"]
    ):
        raise ValueError("Independent inspection must verify the exact turn pair")
    _check_visible_references(item, check)
    return item


def validate_schedule(work):
    """The worker receives immutable references, never a script, URL, credentials or prompt."""
    if (
        set(work)
        != {
            "kind",
            "project",
            "revision",
            "task_revision",
            "session_ref",
            "application",
            "installation",
            "foreground",
            "question",
        }
        or work["kind"] != "browser_observation.v1"
        or not all(
            isinstance(work[k], str) and 0 < len(work[k]) <= 256
            for k in (
                "session_ref",
                "application",
                "installation",
                "project",
                "foreground",
                "question",
            )
        )
        or not re.fullmatch(r"p_[a-f0-9]{8}", work["project"])
        or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", work["application"])
        or any(
            not re.fullmatch("[a-f0-9]{64}", work[k])
            for k in ("question", "foreground")
        )
        or any(
            type(work[k]) is not int or work[k] < 1
            for k in ("revision", "task_revision")
        )
    ):
        raise ValueError(
            "Expected an exact foreground observation and question binding"
        )
    return True


def _scheduled_source(actor, work):
    from agents.webapi.project_folder_routes import _owned_session, require_project_task
    from agents.webapi.system_skill_service import installed_application
    from .geo_review import question_for

    from fastapi import HTTPException

    try:
        installed = installed_application(actor, work["application"])
    except (HTTPException, ValueError, KeyError, OSError, TypeError) as exc:
        raise PermissionError("Scheduled application unavailable") from exc
    if (
        not installed
        or installed[1]["generation"] != work["installation"]
        or "geo.read" not in installed[1]["operations"]
    ):
        raise PermissionError("The application or its effective scope changed")
    binding = require_project_task(
        actor, work["project"], work["session_ref"], work["revision"]
    )
    if binding["revision"] != work["task_revision"]:
        raise PermissionError("Task revision changed")
    session = _owned_session(actor, work["session_ref"])
    rows = list_workspace_session_trajectory(actor.hermes_home, session)
    pins = [
        r
        for r in rows
        if r.get("record_type") == "browser_observation"
        and r.get("project_task") == binding
        and r["artifact"]["expected_hash"] == "sha256:" + work["foreground"]
    ]
    if len(pins) != 1:
        raise PermissionError("Unique foreground observation required")
    raw, _ = reopen_observation(actor, session, pins[0])
    item = json.loads(raw)
    question = question_for(actor, pins[0], item, rows)
    if (
        not question
        or question["sha256"] != work["question"]
        or question["platform"] != "doubao"
        or item["submission"] != "confirmed"
        or item["status"] != "complete"
    ):
        raise PermissionError("Confirmed foreground question required")
    return session, binding, item, question


def submit_scheduled(owner, ctx, ident, schedule, work):
    """Only an explicitly bound device operator may run this protected series."""
    import uuid
    from agents.corework_execution import scheduler_owner
    from agents.sessiondb_dev_selector import require_scheduled_workspace_session
    from services.core_work_service import lock

    validate_schedule(work)
    series_id = schedule.get("series_id")
    if (
        os.environ.get("SEMANTIER_ENVIRONMENT") != "development"
        or not scheduler_owner()
        or not series_id
        or not owner.browser_operator
        or not owner.executor
    ):
        raise PermissionError("Protected DEVELOPMENT browser operator not bound")
    core = owner.core
    scope = schedule["scope"]
    run = "observation-" + uuid.uuid4().hex
    claim = None

    def current():
        context = owner.resolve_context(scope)
        if not all(
            getattr(context, k) == getattr(ctx, k) == v for k, v in scope.items()
        ) or not owner._catalog_allowed(context, series_id, work):
            raise PermissionError("Scheduled observation authority changed")
        row, series = owner._series_load(context, series_id)
        if (
            row["input"] != work
            or series["current_work_id"] != ident
            or series["phase"] != "SERIES_ACTIVE"
            or series["paused"]
            or series.get("pending_action")
            or series["repeat"]["times"] != 2
            or series["interval_seconds"] != 300
            or series["timezone"] != "UTC"
            or series["revision"] != 1
        ):
            raise PermissionError("Exact active bounded series required")
        if claim is not None:
            with lock(context, ident):
                retained = core.validate_execution(
                    context, ident, claim=claim, run_id=run
                )
                if (
                    retained["input"] != work
                    or retained["schedule"]["series_id"] != series_id
                ):
                    raise PermissionError("Observation claim changed")
        # Never promote a background identity to a signed browser principal.
        actor = owner.browser_operator.signed_actor(
            context, series_id, ident, dict(work)
        )
        if (
            not all(getattr(actor, k) == v for k, v in scope.items())
            or not actor.session_token_hash
            or not actor.authenticated
            or actor.membership_status != "active"
        ):
            raise PermissionError("Current signed device owner required")
        session = series["catalog_session"]
        require_scheduled_workspace_session(
            context, session["session_ref"], session["source_scope"]
        )
        source = _scheduled_source(actor, work)
        if source[0] != session["session_ref"]:
            raise PermissionError("Scheduled session changed")
        return actor, source

    actor, (session, binding, foreground, question) = current()
    claim = core.reserve_execution(
        ctx, ident, run_id=run, schedule_version=schedule["version"]
    )
    if claim is None:
        return core.get(ctx, ident)
    # A lost response leaves the native reservation unresolved. Never retry a physical call.
    actor, _ = current()
    from .geo_review import freeze_question

    rows = list_workspace_session_trajectory(actor.hermes_home, session)
    original = next(
        r
        for r in rows
        if r.get("request_id") == foreground["request_id"]
        and r.get("record_type") == "geo_question"
        and r.get("project_task") == binding
    )
    freeze_question(actor, binding, ident, original["source"], work["question"])
    prior_ids = {
        r[k]
        for r in rows
        if r.get("record_type") == "browser_observation"
        for k in ("tool_call_id", "inspection_call_id")
    }
    call, witness = _collect_once(
        owner.browser_operator, current, session, ident, question["query"], prior_ids
    )
    actor, _ = current()
    pin = publish_observation(
        actor,
        session,
        request_id=ident,
        query=question["query"],
        platform="doubao",
        call=call,
        inspection=witness,
        project_task=binding,
        scheduled_foreground=foreground,
    )
    raw, inspection = reopen_observation(actor, session, pin)
    if json.loads(raw)["turn_sha256"] == foreground["turn_sha256"]:
        raise ValueError("Reused foreground turn")
    current()
    return core.finish_execution(
        ctx,
        ident,
        claim=claim,
        run_id=run,
        result=dict(
            observation_sha256=_digest(raw),
            inspection_sha256=_digest(inspection),
            tool_call_id=call[0],
            inspection_call_id=witness[0],
        ),
    )


def _collect_once(operator, current, session, ident, query, prior_ids):
    """No repeat on denial, partial response, transport error or unknown submit."""
    actor, _ = current()
    call = operator.collect(actor, session, ident, query)
    if (
        call[0] in prior_ids
        or call[1].get("submission") != "confirmed"
        or call[1].get("status") != "complete"
    ):
        raise ValueError("Observation outcome requires reconciliation")
    actor, _ = current()
    witness = operator.inspect_turn(actor, session, ident, query)
    if witness[0] in prior_ids or witness[0] == call[0]:
        raise ValueError("Distinct physical inspection required")
    return call, witness
