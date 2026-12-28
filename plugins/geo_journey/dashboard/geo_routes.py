"""Project-bound read of existing signed observations. Never submit from a read."""

import hashlib
import json
import re

from fastapi import APIRouter, HTTPException, Request, Response

from agents.webapi.system_skill_service import require_application_operation
from agents.route_policy import RouteAuthorizationClass
from agents.webapi.deps import require_route_authorization, require_hosted_csrf
from .geo_review import (
    Review,
    question_for,
    reviews,
    retain_review,
    public_review,
    read_document,
)
from agents.webapi.project_folder_routes import require_project_task, _owned_session
from agents.workspace_session_logs import list_workspace_session_trajectory
from .browser_observation import reopen_observation

from agents.webapi.session_routes import (
    _list_workspace_sessions_primary,
    _to_semantier_session_summary,
)
from agents.webapi.project_folder_routes import (
    fenced_native_delivery_intake,
    _native_owner,
    _scope,
    _require_current_root,
    _owned_session_on_native_connection,
)

router = APIRouter(tags=["geo"])


def _actor(request, response):
    actor = require_route_authorization(
        request,
        authorization_class=RouteAuthorizationClass.SELF_ONLY,
        route_hint=request.method + " " + request.scope["route"].path,
    )
    if (
        actor.membership_status != "active"
        or not actor.session_token_hash
        or not all(_scope(actor).values())
    ):
        raise HTTPException(403, "GEO_SCOPE_UNAVAILABLE")
    require_application_operation(
        request, actor, "geo.review" if request.method == "POST" else "geo.read"
    )
    response.headers["Cache-Control"] = "private, no-store"
    return actor


def _pins(actor, session, binding):
    scoped = [
        pin
        for pin in list_workspace_session_trajectory(actor.hermes_home, session)
        if pin.get("record_type") in {"browser_observation", "geo_question"}
        and pin.get("project_task") == binding
        and pin.get("user_id") == actor.user_id
        and pin.get("organization_id") == actor.organization_id
        and pin.get("workspace_id") == actor.workspace_id
        and pin.get("session_id") == session
    ]
    observed = {
        row["request_id"]
        for row in scoped
        if row["record_type"] == "browser_observation"
    }
    return [row for row in scoped if row["request_id"] in observed]


def _revision(pins):
    return hashlib.sha256(
        json.dumps(pins, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@router.get("/v1/geo.read/cases")
def cases(request: Request, response: Response):
    actor = _actor(request, response)
    q = request.query_params
    if (
        set(q) != {"project", "revision"}
        or len(q.multi_items()) != 2
        or not re.fullmatch(r"p_[a-f0-9]{8}", q["project"])
        or not re.fullmatch(r"[1-9][0-9]{0,14}", q["revision"])
    ):
        raise HTTPException(400, "INVALID_GEO_QUERY")
    project = q["project"]
    revision = int(q["revision"])
    recent = _list_workspace_sessions_primary(actor, limit=50)
    records = []
    with _native_owner(actor, read_only=True, include_session_owner=True) as (
        pdb,
        conn,
        db,
    ):
        _require_current_root(actor, pdb, conn, project, revision)
        for row in recent:
            summary = _to_semantier_session_summary(row, actor)
            key = summary["key"]
            internal = _owned_session_on_native_connection(actor, db, conn, key)
            try:
                task = pdb.get_hosted_project_task(
                    conn, project, internal, owner=_scope(actor)
                )
            except ValueError as exc:
                if str(exc) == "PROJECT_TASK_UNAVAILABLE":
                    continue
                raise
            binding = {"logical_project_id": project, "session_ref": key, **task}
            pins = _pins(actor, internal, binding)
            if pins:
                records.append(
                    {
                        "binding": binding,
                        "label": summary["label"],
                        "version": _revision(pins),
                    }
                )
    return {"scope": _scope(actor), "cases": records, "recent_limit": 50}


def _task(request, response):
    actor = _actor(request, response)
    q = request.query_params
    if (
        set(q) != {"project", "session", "revision", "task_revision"}
        or len(q.multi_items()) != 4
        or not re.fullmatch(r"p_[a-f0-9]{8}", q["project"])
        or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", q["session"])
        or not all(
            re.fullmatch(r"[1-9][0-9]{0,14}", q[k])
            for k in ("revision", "task_revision")
        )
    ):
        raise HTTPException(400, "INVALID_GEO_QUERY")

    def current():
        return require_project_task(
            actor, q["project"], q["session"], int(q["revision"])
        )

    binding = current()
    if binding["revision"] != int(q["task_revision"]):
        raise HTTPException(409, "GEO_TASK_CHANGED")
    session = _owned_session(actor, q["session"])
    return actor, session, binding, current


def _read(actor, session, binding, current):
    rows = []
    seen = set()
    try:
        pins = _pins(actor, session, binding)
        for pin in pins:
            if pin["record_type"] != "browser_observation":
                continue
            raw, witness = reopen_observation(actor, session, pin)
            item = json.loads(raw)
            digest = hashlib.sha256(raw).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            rows.append(
                {
                    **{
                        key: item.get(key)
                        for key in (
                            "request_id",
                            "query",
                            "platform",
                            "product_surface",
                            "model_label",
                            "search_mode",
                            "status",
                            "observed_at",
                            "answer",
                            "answer_sha256",
                            "citation_status",
                            "turn_sha256",
                            "collector_sha256",
                            "submission",
                        )
                    },
                    "citations": [
                        {
                            key: ref.get(key)
                            for key in (
                                "locator",
                                "classification",
                                "marker",
                                "title",
                                "url",
                                "source_locator",
                                "source_url",
                            )
                        }
                        for ref in item["citations"]
                    ],
                    "question": question_for(actor, pin, item, pins),
                    "tool_call_id": pin["tool_call_id"],
                    "inspection_call_id": pin["inspection_call_id"],
                    "observation_sha256": digest,
                    "inspection_sha256": hashlib.sha256(witness).hexdigest(),
                }
            )
    except (ValueError, TypeError, KeyError, OSError, AttributeError):
        raise HTTPException(409, "GEO_EVIDENCE_UNAVAILABLE") from None
    if current() != binding:
        raise HTTPException(409, "GEO_TASK_CHANGED")
    return {
        "scope": _scope(actor),
        "binding": binding,
        "observations": rows,
        "reviews": [
            public_review(record) for record in reviews(actor, session, binding)
        ],
        "version": _revision(pins),
    }


@router.get("/v1/geo.read/observations")
def observations(request: Request, response: Response):
    return _read(*_task(request, response))


@router.post("/v1/geo.review/reviews")
def record_review(command: Review, request: Request, response: Response):
    require_hosted_csrf(request)
    actor, session, binding, current = _task(request, response)
    observed = _read(actor, session, binding, current)

    ref = binding["session_ref"]
    expected = {
        "logical_project_id": binding["logical_project_id"],
        "project_binding_revision": binding["project_binding_revision"],
        "source_task_revision": binding["revision"],
        "target_task_revision": binding["revision"],
    }
    try:
        with fenced_native_delivery_intake(actor, ref, ref) as fence:
            fence.task_receipt(expected)

            def verify():
                require_application_operation(request, actor, "geo.review")
                fence.task_receipt(expected)
                if _revision(_pins(actor, session, binding)) != command.version:
                    raise HTTPException(409, "GEO_EVIDENCE_CHANGED")

            return retain_review(actor, session, binding, command, observed, verify)
    except (ValueError, OSError):
        raise HTTPException(409, "GEO_REVIEW_UNAVAILABLE") from None


@router.get("/v1/geo.read/reviews/{digest}")
def document(digest: str, request: Request, response: Response):
    actor, session, binding, current = _task(request, response)
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise HTTPException(404, "GEO_DOCUMENT_UNAVAILABLE")
    for record in reviews(actor, session, binding):
        try:
            raw = read_document(record, digest, actor)
        except (ValueError, OSError):
            raise HTTPException(409, "GEO_DOCUMENT_CHANGED") from None
        if raw is not None and current() == binding:
            return Response(
                raw,
                media_type="text/markdown",
                headers={
                    "Cache-Control": "private, no-store",
                    "X-Content-SHA256": "sha256:" + digest,
                    "X-Content-Type-Options": "nosniff",
                },
            )
    raise HTTPException(404, "GEO_DOCUMENT_UNAVAILABLE")
