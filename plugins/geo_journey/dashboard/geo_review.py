"""Internal, content-addressed review exports. No model or publishing capability."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from agents.workspace_session_logs import (
    append_workspace_session_trajectory,
    list_workspace_session_trajectory,
)
from .browser_observation import _store, _scope
from storage.workspace_artifact_blob_store import WorkspaceArtifactBlobStore


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: str = Field(pattern=r"^[a-f0-9]{64}$")
    selected: str = Field(pattern=r"^[a-f0-9]{64}$")
    decision: Literal["observe", "gather", "draft"]
    channel: Literal["website", "community", "editorial"] | None = None
    note: str = Field(max_length=8000)

    @model_validator(mode="after")
    def validate_draft(self):
        if self.decision == "draft":
            if not self.channel or not self.note.strip():
                raise ValueError("A channel and operator text are required")
        elif self.channel:
            raise ValueError("Only drafts have a channel")
        if any(ord(c) < 32 and c not in "\n\t" for c in self.note):
            raise ValueError("Invalid control character")
        return self


def _literal(value):
    # All external and operator text remains inert, including Markdown and URLs.
    return "\n\n" + "\n".join("    " + line for line in value.splitlines()) + "\n\n"


def reviews(actor, session, binding):
    scope = _scope(actor, session)
    return [
        r
        for r in list_workspace_session_trajectory(actor.hermes_home, session)
        if r.get("record_type") == "geo_review"
        and r.get("project_task") == binding
        and all(r.get(k) == v for k, v in scope.items())
    ]


def public_review(record):
    return {
        **{k: record[k] for k in ("version", "selected", "decision", "channel")},
        "documents": [
            {"kind": kind, "sha256": member["expected_hash"].removeprefix("sha256:")}
            for kind, member in record["documents"].items()
        ],
    }


def read_document(record, digest, actor):
    for member in record["documents"].values():
        if member["expected_hash"] == "sha256:" + digest:
            store = WorkspaceArtifactBlobStore(
                ctx=actor, max_bytes=member["expected_size"]
            )
            with store.exact_get(**member) as stream:
                return stream.read()
    return None


def retain_review(actor, session, binding, command, observed, verify):
    scope = _scope(actor, session)
    if command.version != observed["version"] or not any(
        r["observation_sha256"] == command.selected for r in observed["observations"]
    ):
        raise ValueError("GEO_EVIDENCE_CHANGED")
    receipt = {
        **scope,
        "record_type": "geo_review",
        "project_task": binding,
        **command.model_dump(exclude={"note"}),
    }
    body = [
        "# GEO · 观察核查 / Observation review",
        _literal(binding["logical_project_id"] + " / " + binding["session_ref"]),
        "观察版本 / Revision · " + command.version,
        "关注记录 / Focus · " + command.selected,
        "内部选择 / Internal choice · " + command.decision,
        "仅记录已观察的回答。未核实品牌归属、准确性或因果关系。未发布。\n\nObserved answers only. Attribution, accuracy and causation remain unverified. No publication.",
    ]
    if command.decision != "draft" and command.note:
        body.extend(["## 备注 / Reviewer note", _literal(command.note)])
    for i, row in enumerate(observed["observations"], 1):
        body.extend(
            [
                f"## {i}",
                _literal(
                    row["platform"] + " · " + row["observed_at"] + " · " + row["status"]
                ),
                _literal(row["query"]),
                _literal(row["answer"]),
                "SHA-256 · " + row["observation_sha256"],
                "见证 / Witness · " + row["inspection_sha256"],
                _literal(row["citation_status"] or "unknown"),
            ]
        )
        if question := row.get("question"):
            body.append(
                _literal(
                    " · ".join(
                        (question["cohort"], question["alias"], question["sha256"])
                    )
                )
            )
        for ref in row["citations"]:
            body.append(_literal(" · ".join(str(v) for v in ref.values() if v)))
    raw = "\n\n".join(body).encode()
    if len(raw) > 2_000_000:
        raise ValueError("GEO_REPORT_TOO_LARGE")
    docs = {"report": _store(actor, session, command.version, "review.md", raw)}
    if command.decision == "draft":
        text = (
            "# GEO · 内部草稿 / Internal draft · "
            + command.channel
            + "\n\n未授权发布 / No publication authority\n\n"
            + docs["report"]["expected_hash"]
            + "\n\n"
            + command.selected
            + _literal(command.note)
        )
        docs["draft"] = _store(
            actor, session, command.version, "draft.md", text.encode()
        )
    receipt["documents"] = docs
    append_workspace_session_trajectory(
        actor.hermes_home,
        session_id=session,
        record=receipt,
        if_absent=True,
        before_append=verify,
    )
    return public_review(receipt)


class Question(BaseModel):
    """Operator-selected Project document. Never authorizes a submission."""

    model_config = ConfigDict(extra="forbid", strict=True)
    platform: Literal["kimi", "doubao", "yuanbao", "qianwen", "deepseek"]
    query: str = Field(min_length=1, max_length=2048)
    cohort: Literal["brand", "intent"]
    alias: str = Field(min_length=1, max_length=160)
    positioning: str = Field(min_length=1, max_length=8000)


def freeze_question(actor, binding, request_id, path, expected_sha256):
    """Pin exact local Project input before collection. No browser capability."""
    from agents.webapi.project_file_owner import read_file
    from agents.webapi.project_folder_routes import (
        _native_owner,
        _owned_session,
        _require_current_root,
        require_project_task,
        fenced_native_delivery_intake,
    )
    from .browser_observation import _digest

    ref = binding["session_ref"]
    project = binding["logical_project_id"]
    revision = binding["project_binding_revision"]
    if require_project_task(actor, project, ref, revision) != binding:
        raise ValueError("GEO_TASK_CHANGED")
    session = _owned_session(actor, ref)
    scope = _scope(actor, session)
    with _native_owner(actor, read_only=True) as (pdb, conn):
        root = _require_current_root(actor, pdb, conn, project, revision)
        raw = read_file(actor.workspace_root, root, path)
    if _digest(raw) != expected_sha256 or len(raw) > 65536:
        raise ValueError("GEO_QUESTION_CHANGED")
    question = Question.model_validate_json(raw)
    with fenced_native_delivery_intake(actor, ref, ref) as fence:
        fence.task_receipt(
            dict(
                logical_project_id=project,
                project_binding_revision=revision,
                source_task_revision=binding["revision"],
                target_task_revision=binding["revision"],
            )
        )
        record = dict(
            scope,
            record_type="geo_question",
            request_id=request_id,
            project_task=binding,
            source=path,
            artifact=_store(actor, session, request_id, "question.txt", raw),
        )

        def check():
            for old in list_workspace_session_trajectory(actor.hermes_home, session):
                if (
                    old.get("request_id") == request_id
                    and old != record
                    and old.get("record_type")
                    in {"browser_observation", "geo_question"}
                ):
                    raise ValueError("GEO_REQUEST_ALREADY_BOUND")

        append_workspace_session_trajectory(
            actor.hermes_home,
            session_id=session,
            record=record,
            if_absent=True,
            before_append=check,
        )
    return question


def question_for(actor, pin, item, trajectory):
    for row in trajectory:
        if row == pin:
            return None
        if (
            row.get("record_type") != "geo_question"
            or row.get("request_id") != pin["request_id"]
        ):
            continue
        if any(
            row.get(k) != pin[k]
            for k in (
                "user_id",
                "workspace_id",
                "organization_id",
                "session_id",
                "project_task",
            )
        ):
            raise ValueError("GEO_QUESTION_SCOPE")
        artifact = row["artifact"]
        store = WorkspaceArtifactBlobStore(ctx=actor, max_bytes=65536)
        with store.exact_get(**artifact) as stream:
            question = Question.model_validate_json(stream.read())
        if question.platform != item["platform"] or question.query != item["query"]:
            raise ValueError("GEO_QUESTION_MISMATCH")
        return dict(
            **question.model_dump(),
            sha256=artifact["expected_hash"].removeprefix("sha256:"),
        )
    raise ValueError("GEO_EVIDENCE_CHANGED")
