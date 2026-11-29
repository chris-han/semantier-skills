from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from storage import hosted_postgres as hosted
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_utc_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _db_path() -> Path:
    from gateway.execution_boundary import current_execution_boundary
    boundary = current_execution_boundary()
    if boundary is not None and boundary.audit_metadata.get('authority_source') == 'semantier_authenticated_context':
        from contracts.workflow_execution import meeting_context_from_execution_boundary
        return _store_path_for_context(meeting_context_from_execution_boundary())
    root = (
        Path(os.environ.get("SEMANTIER_LOCAL_STATE_DIR") or ".semantier-home")
        .expanduser()
        .resolve()
    )
    root.mkdir(parents=True, exist_ok=True)
    return root / "state.db"


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _canonical_json_array(values: list[Any]) -> str:
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))


def _hash_id(prefix: str, values: list[Any], *, length: int = 24) -> str:
    raw = _canonical_json_array(values).encode("utf-8")
    return f"{prefix}_{hashlib.sha256(raw).hexdigest()[:length]}"


def _monitor_id(workspace_id: str, event_id: str, event_revision_id: str) -> str:
    raw = f"{workspace_id}\0{event_id}\0{event_revision_id}".encode("utf-8")
    return f"m_{hashlib.sha256(raw).hexdigest()[:24]}"


def _negotiation_id(workspace_id: str, event_id: str, event_revision_id: str) -> str:
    return _hash_id(
        "neg",
        ["meeting_time_negotiation:v1", workspace_id, event_id, event_revision_id],
    )


TERMINAL_RSVP_STATUSES = {"accepted", "declined", "tentative"}
NON_TERMINAL_RSVP_STATUSES = {"needs_action", "unknown"}
ALL_RSVP_STATUSES = TERMINAL_RSVP_STATUSES | NON_TERMINAL_RSVP_STATUSES
DEFAULT_MAX_FOLLOWUPS = 3
TERMINAL_NEGOTIATION_STATUSES = {
    "consented",
    "requester_decided",
    "cancelled",
    "expired",
    "failed",
}
FOLLOWUP_CRON_STATUSES = {
    "not_created",
    "active",
    "paused",
    "disabled",
    "failed",
    "removed",
    "repair_required",
}
NEGOTIATION_CASE_LOCK_TTL_SECONDS = 90
_UNSET = object()
GUARDED_NEGOTIATION_PATCH_FIELDS = {
    "negotiation_id",
    "workspace_id",
    "monitor_id",
    "event_id",
    "event_revision_id",
    "calendar_id",
    "creator_user_id",
    "status",
    "created_at",
    "organization_id",
    "workflow_binding_json",
    "workflow_binding_hash",
}


def _store_path_for_context(ctx) -> Path:
    """Authenticated IO uses the governed workspace, never process scratch state."""
    if not ctx.authenticated or not ctx.workspace_id or ctx.workspace_id == 'public':
        raise ValueError('WORKFLOW_AUTHENTICATED_CONTEXT_REQUIRED')
    root = Path(ctx.workspace_root).resolve()
    home = Path(ctx.hermes_home).resolve()
    if not home.is_relative_to(root):
        raise ValueError('WORKFLOW_PATH_OUTSIDE_WORKSPACE')
    path = (home / 'state.db').resolve()
    if not path.is_relative_to(root):
        raise ValueError('WORKFLOW_PATH_OUTSIDE_WORKSPACE')
    return path


def store_for_context(ctx) -> "MeetingCoordinatorStore":
    workspace_path = _store_path_for_context(ctx)
    if os.environ.get('SEMANTIER_RUNTIME_MODE') == 'tasks':
        from agents.task_bootstrap import configure
        return MeetingCoordinatorStore(configure() / 'state.db')
    return MeetingCoordinatorStore(workspace_path)


def store_for_workspace(workspace_id: str) -> "MeetingCoordinatorStore":
    """Channel adapters pass only a verified governed workspace binding."""
    from agents.gateway_identity import ensure_workspace_paths
    if not workspace_id or workspace_id == 'public':
        raise ValueError('WORKFLOW_SCOPE_REQUIRED')
    root, home = ensure_workspace_paths(workspace_id)
    root, home = root.resolve(), home.resolve()
    path = (home / 'state.db').resolve()
    if not home.is_relative_to(root) or not path.is_relative_to(root):
        raise ValueError('WORKFLOW_PATH_OUTSIDE_WORKSPACE')
    return MeetingCoordinatorStore(path)


class MeetingCoordinatorStore:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path is not None else _db_path()
        if not hosted.enabled():
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        if hosted.enabled():
            return hosted.connect_authority('execution', self.path)
        # This database is shared with the core responsibility/timer owners.
        # Establish their journal policy before concurrent domain writes begin.
        conn = sqlite3.connect(str(self.path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    def _ensure_schema(self) -> None:
        if hosted.enabled():
            with self._connect() as conn:
                hosted.require_meeting_ready(conn)
            return
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meeting_rsvp_monitors (
                    monitor_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    creator_user_id TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    event_revision_id TEXT NOT NULL,
                    calendar_id TEXT NOT NULL,
                    cron_job_id TEXT,
                    creator_delivery_binding_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    last_start_error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT,
                    last_checked_at TEXT,
                    payload_json TEXT NOT NULL,
                    UNIQUE(workspace_id, event_id, event_revision_id)
                );
                CREATE TABLE IF NOT EXISTS meeting_rsvp_attendees (
                    monitor_id TEXT NOT NULL,
                    attendee_user_id TEXT NOT NULL,
                    message_user_id TEXT,
                    display_name TEXT,
                    response_status TEXT NOT NULL,
                    last_response_at TEXT,
                    last_followup_at TEXT,
                    followup_count INTEGER NOT NULL DEFAULT 0,
                    delivery_status TEXT NOT NULL,
                    escalated_at TEXT,
                    PRIMARY KEY(monitor_id, attendee_user_id)
                );
                CREATE TABLE IF NOT EXISTS meeting_rsvp_followups (
                    followup_id TEXT PRIMARY KEY,
                    monitor_id TEXT NOT NULL,
                    attendee_user_id TEXT NOT NULL,
                    round_number INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    message_channel TEXT NOT NULL,
                    message_id TEXT,
                    error_detail TEXT,
                    created_at TEXT NOT NULL,
                    sent_at TEXT
                );
                CREATE TABLE IF NOT EXISTS meeting_rsvp_escalations (
                    escalation_id TEXT PRIMARY KEY,
                    monitor_id TEXT NOT NULL,
                    attendee_user_id TEXT NOT NULL,
                    creator_user_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    delivery_task_id TEXT,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS meeting_rsvp_delivery_tasks (
                    delivery_task_id TEXT PRIMARY KEY,
                    monitor_id TEXT NOT NULL,
                    workspace_id TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    target_user_id TEXT NOT NULL,
                    delivery_binding_json TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    next_attempt_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    result_detail TEXT
                );
                CREATE TABLE IF NOT EXISTS meeting_rsvp_workspace_state (
                    workspace_id TEXT PRIMARY KEY,
                    delivery_retry_scheduler_status TEXT NOT NULL,
                    delivery_retry_scheduler_detail TEXT,
                    max_followups INTEGER NOT NULL DEFAULT 3,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS meeting_time_negotiations (
                    negotiation_id TEXT PRIMARY KEY,
                    monitor_id TEXT NOT NULL,
                    workspace_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    event_revision_id TEXT NOT NULL,
                    calendar_id TEXT NOT NULL,
                    creator_user_id TEXT NOT NULL,
                    session_id TEXT NOT NULL DEFAULT '',
                    declined_attendee_user_id TEXT,
                    status TEXT NOT NULL CHECK (status IN (
                        'pending_decliner_input',
                        'collecting_votes',
                        'awaiting_requester_decision',
                        'consented',
                        'requester_decided',
                        'cancelled',
                        'expired',
                        'failed'
                    )),
                    current_round INTEGER NOT NULL CHECK (current_round >= 0),
                    max_rounds INTEGER NOT NULL CHECK (max_rounds >= 1),
                    duration_minutes INTEGER NOT NULL,
                    timezone TEXT NOT NULL,
                    original_start_time TEXT NOT NULL,
                    original_end_time TEXT NOT NULL,
                    selected_slot_json TEXT,
                    creator_delivery_binding_json TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    last_agent_error TEXT,
                    failure_reason TEXT CHECK (failure_reason IS NULL OR failure_reason IN (
                        'failed_config',
                        'failed_delivery',
                        'failed_calendar_update',
                        'stale_meeting_revision',
                        'unsafe_runtime_error'
                    )),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT,
                    terminal_authority TEXT,
                    terminal_at TEXT,
                    terminal_reason TEXT,
                    terminal_event_revision_id TEXT,
                    kanban_task_id TEXT,
                    followup_cron_job_id TEXT,
                    followup_cron_status TEXT NOT NULL DEFAULT 'not_created',
                    followup_cron_last_tick_at TEXT,
                    followup_cron_failure_count INTEGER NOT NULL DEFAULT 0,
                    next_followup_at TEXT,
                    expires_at_utc TEXT NOT NULL,
                    finalize_status TEXT NOT NULL DEFAULT 'not_started',
                    finalize_attempt_id TEXT,
                    trigger_attendee_user_ids_json TEXT NOT NULL,
                    UNIQUE(monitor_id, event_revision_id),
                    FOREIGN KEY(monitor_id) REFERENCES meeting_rsvp_monitors(monitor_id)
                );
                CREATE INDEX IF NOT EXISTS idx_meeting_time_negotiations_workspace_status
                ON meeting_time_negotiations(workspace_id, status, updated_at);
                CREATE INDEX IF NOT EXISTS idx_meeting_time_negotiations_expiry
                ON meeting_time_negotiations(status, expires_at_utc);
                CREATE TABLE IF NOT EXISTS meeting_time_negotiation_participants (
                    negotiation_id TEXT NOT NULL,
                    attendee_user_id TEXT NOT NULL,
                    message_user_id TEXT,
                    display_name TEXT,
                    role TEXT NOT NULL CHECK (role IN ('decliner', 'attendee', 'requester')),
                    required_for_consent INTEGER NOT NULL CHECK (required_for_consent IN (0, 1)),
                    latest_response_status TEXT NOT NULL CHECK (latest_response_status IN (
                        'unknown',
                        'asked',
                        'accepted_slot',
                        'declined_slot',
                        'proposed_slot',
                        'abstained'
                    )),
                    latest_slot_id TEXT,
                    last_contacted_at TEXT,
                    last_response_at TEXT,
                    followup_count INTEGER NOT NULL DEFAULT 0,
                    last_followup_at TEXT,
                    delivery_status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(negotiation_id, attendee_user_id),
                    FOREIGN KEY(negotiation_id) REFERENCES meeting_time_negotiations(negotiation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_meeting_time_participants_delivery
                ON meeting_time_negotiation_participants(negotiation_id, delivery_status, last_contacted_at);

                CREATE TABLE IF NOT EXISTS meeting_time_negotiation_case_locks (
                    negotiation_id TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    lease_expires_at TEXT NOT NULL,
                    acquired_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(negotiation_id) REFERENCES meeting_time_negotiations(negotiation_id)
                        ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS meeting_time_negotiation_followup_crons (
                    owner_profile TEXT NOT NULL,
                    owner_idempotency_key TEXT NOT NULL DEFAULT '',
                    workspace_id TEXT NOT NULL,
                    negotiation_id TEXT NOT NULL,
                    cron_name TEXT NOT NULL,
                    cron_job_id TEXT,
                    status TEXT NOT NULL DEFAULT 'active',
                    acquired_at TEXT NOT NULL,
                    lease_expires_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (workspace_id, negotiation_id, cron_name),
                    FOREIGN KEY(negotiation_id) REFERENCES meeting_time_negotiations(negotiation_id)
                        ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_meeting_time_negotiation_followup_crons_status
                ON meeting_time_negotiation_followup_crons(workspace_id, status, lease_expires_at);
                CREATE INDEX IF NOT EXISTS idx_meeting_time_negotiation_followup_crons_owner
                ON meeting_time_negotiation_followup_crons(owner_profile, owner_idempotency_key);

                CREATE TABLE IF NOT EXISTS meeting_time_candidate_slots (
                    slot_id TEXT PRIMARY KEY,
                    negotiation_id TEXT NOT NULL,
                    proposed_by_user_id TEXT NOT NULL,
                    round_number INTEGER NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    timezone TEXT NOT NULL,
                    source_text TEXT,
                    status TEXT NOT NULL CHECK (status IN ('candidate', 'superseded', 'selected', 'rejected')),
                    created_at TEXT NOT NULL,
                    UNIQUE(negotiation_id, start_time, end_time, timezone),
                    FOREIGN KEY(negotiation_id) REFERENCES meeting_time_negotiations(negotiation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_meeting_time_slots_case_round
                ON meeting_time_candidate_slots(negotiation_id, round_number, status);
                CREATE INDEX IF NOT EXISTS idx_meeting_time_slots_replay
                ON meeting_time_candidate_slots(negotiation_id, created_at, slot_id);

                CREATE TABLE IF NOT EXISTS meeting_time_negotiation_messages (
                    message_event_id TEXT PRIMARY KEY,
                    negotiation_id TEXT NOT NULL,
                    direction TEXT NOT NULL CHECK (direction IN ('outbound', 'inbound')),
                    participant_user_id TEXT NOT NULL,
                    message_channel TEXT NOT NULL,
                    message_id TEXT,
                    message_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    kanban_comment_id TEXT,
                    agent_trace_ref TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(message_channel, message_id),
                    FOREIGN KEY(negotiation_id) REFERENCES meeting_time_negotiations(negotiation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_meeting_time_messages_correlation
                ON meeting_time_negotiation_messages(
                    negotiation_id, participant_user_id, message_type, created_at
                );
                CREATE INDEX IF NOT EXISTS idx_meeting_time_messages_replay
                ON meeting_time_negotiation_messages(negotiation_id, created_at, message_event_id);

                CREATE TABLE IF NOT EXISTS meeting_time_negotiation_votes (
                    vote_id TEXT PRIMARY KEY,
                    negotiation_id TEXT NOT NULL,
                    slot_id TEXT NOT NULL,
                    attendee_user_id TEXT NOT NULL,
                    vote TEXT NOT NULL CHECK (vote IN ('yes', 'no', 'propose_alternative')),
                    alternative_slot_id TEXT,
                    note TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(negotiation_id, slot_id, attendee_user_id),
                    FOREIGN KEY(negotiation_id) REFERENCES meeting_time_negotiations(negotiation_id),
                    FOREIGN KEY(slot_id) REFERENCES meeting_time_candidate_slots(slot_id)
                );
                CREATE INDEX IF NOT EXISTS idx_meeting_time_votes_replay
                ON meeting_time_negotiation_votes(negotiation_id, created_at, vote_id);

                CREATE TABLE IF NOT EXISTS meeting_time_finalize_attempts (
                    finalize_attempt_id TEXT PRIMARY KEY,
                    finalize_idempotency_key TEXT NOT NULL UNIQUE,
                    negotiation_id TEXT NOT NULL,
                    event_revision_id TEXT NOT NULL,
                    selected_slot_id TEXT NOT NULL,
                    decision_source TEXT NOT NULL CHECK (
                        decision_source IN ('consent', 'requester_final_decision')
                    ),
                    requested_by_user_id TEXT NOT NULL,
                    calendar_update_payload_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN (
                        'pending',
                        'calendar_update_started',
                        'calendar_update_succeeded',
                        'calendar_update_failed_retryable',
                        'calendar_update_failed_permanent'
                    )),
                    next_retry_at TEXT,
                    calendar_update_result_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    CHECK (
                        status != 'calendar_update_failed_retryable'
                        OR next_retry_at IS NOT NULL
                    ),
                    FOREIGN KEY(negotiation_id) REFERENCES meeting_time_negotiations(negotiation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_meeting_time_finalize_replay
                ON meeting_time_finalize_attempts(negotiation_id, created_at, finalize_attempt_id);

                CREATE TABLE IF NOT EXISTS meeting_time_negotiation_events (
                    event_id TEXT PRIMARY KEY,
                    negotiation_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor_type TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    prior_state TEXT,
                    next_state TEXT,
                    prior_state_version INTEGER,
                    next_state_version INTEGER,
                    kanban_task_id TEXT,
                    kanban_run_id INTEGER,
                    payload_hash TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(negotiation_id) REFERENCES meeting_time_negotiations(negotiation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_meeting_time_events_replay
                ON meeting_time_negotiation_events(negotiation_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_meeting_time_events_type
                ON meeting_time_negotiation_events(negotiation_id, event_type);
                """
            )
            attendee_columns = {
                row["name"]
                for row in conn.execute(
                    "PRAGMA table_info(meeting_rsvp_attendees)"
                ).fetchall()
            }
            if "negotiation_status" not in attendee_columns:
                conn.execute(
                    "ALTER TABLE meeting_rsvp_attendees ADD COLUMN negotiation_status TEXT NOT NULL DEFAULT 'none'"
                )
            if "negotiation_id" not in attendee_columns:
                conn.execute(
                    "ALTER TABLE meeting_rsvp_attendees ADD COLUMN negotiation_id TEXT"
                )
            if "followup_count" not in attendee_columns:
                conn.execute(
                    "ALTER TABLE meeting_rsvp_attendees ADD COLUMN followup_count INTEGER NOT NULL DEFAULT 0"
                )
                attendee_columns.add("followup_count")
            if "last_followup_at" not in attendee_columns:
                conn.execute(
                    "ALTER TABLE meeting_rsvp_attendees ADD COLUMN last_followup_at TEXT"
                )
                attendee_columns.add("last_followup_at")
            columns = {
                row["name"]
                for row in conn.execute(
                    "PRAGMA table_info(meeting_rsvp_workspace_state)"
                ).fetchall()
            }
            if "max_followups" not in columns:
                conn.execute(
                    "ALTER TABLE meeting_rsvp_workspace_state ADD COLUMN max_followups INTEGER NOT NULL DEFAULT 3"
                )
            negotiation_columns = {
                row["name"]
                for row in conn.execute(
                    "PRAGMA table_info(meeting_time_negotiations)"
                ).fetchall()
            }
            for col_name in (
                "session_id",
                "followup_cron_job_id",
                "followup_cron_status",
                "followup_cron_last_tick_at",
                "followup_cron_failure_count",
                "next_followup_at",
                "terminal_authority",
                "terminal_at",
                "terminal_reason",
                "terminal_event_revision_id",
            ):
                if col_name in negotiation_columns:
                    continue
                if col_name == "session_id":
                    conn.execute(
                        "ALTER TABLE meeting_time_negotiations ADD COLUMN session_id TEXT NOT NULL DEFAULT ''"
                    )
                elif col_name == "followup_cron_status":
                    conn.execute(
                        "ALTER TABLE meeting_time_negotiations ADD COLUMN followup_cron_status TEXT NOT NULL DEFAULT 'not_created'"
                    )
                elif col_name == "followup_cron_failure_count":
                    conn.execute(
                        "ALTER TABLE meeting_time_negotiations ADD COLUMN followup_cron_failure_count INTEGER NOT NULL DEFAULT 0"
                    )
                else:
                    conn.execute(
                        f"ALTER TABLE meeting_time_negotiations ADD COLUMN {col_name} TEXT"
                    )
                negotiation_columns.add(col_name)
            if "kanban_task_id" not in negotiation_columns:
                conn.execute(
                    "ALTER TABLE meeting_time_negotiations ADD COLUMN kanban_task_id TEXT"
                )
                negotiation_columns.add("kanban_task_id")
            conn.execute(
                """
                UPDATE meeting_time_negotiations
                SET session_id = COALESCE(
                    NULLIF(json_extract(payload_json, '$.session_id'), ''),
                    NULLIF(json_extract(payload_json, '$.creator_delivery_binding.session_id'), ''),
                    session_id
                )
                WHERE COALESCE(session_id, '') = ''
                  AND json_valid(payload_json)
                  AND COALESCE(
                      json_extract(payload_json, '$.session_id'),
                      json_extract(payload_json, '$.creator_delivery_binding.session_id'),
                      ''
                  ) != ''
                """
            )
            participant_columns = {
                row["name"]
                for row in conn.execute(
                    "PRAGMA table_info(meeting_time_negotiation_participants)"
                ).fetchall()
            }
            if "followup_count" not in participant_columns:
                conn.execute(
                    "ALTER TABLE meeting_time_negotiation_participants ADD COLUMN followup_count INTEGER NOT NULL DEFAULT 0"
                )
            if "last_followup_at" not in participant_columns:
                conn.execute(
                    "ALTER TABLE meeting_time_negotiation_participants ADD COLUMN last_followup_at TEXT"
                )
            self._remove_negotiation_process_control_columns(
                conn, columns=negotiation_columns
            )
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS meeting_workflow_execution_receipts (
                    receipt_hash TEXT PRIMARY KEY,
                    negotiation_id TEXT NOT NULL,
                    event_count INTEGER NOT NULL,
                    evidence_json TEXT NOT NULL,
                    UNIQUE(negotiation_id,event_count)
                );
                CREATE TRIGGER IF NOT EXISTS meeting_receipt_no_update BEFORE UPDATE ON meeting_workflow_execution_receipts
                BEGIN SELECT RAISE(ABORT, 'WORKFLOW_RECEIPT_IMMUTABLE'); END;
                CREATE TRIGGER IF NOT EXISTS meeting_receipt_no_delete BEFORE DELETE ON meeting_workflow_execution_receipts
                BEGIN SELECT RAISE(ABORT, 'WORKFLOW_RECEIPT_IMMUTABLE'); END;
            """)
            event_columns = {row['name'] for row in conn.execute('PRAGMA table_info(meeting_time_negotiation_events)')}
            if 'event_sequence' not in event_columns:
                conn.execute('ALTER TABLE meeting_time_negotiation_events ADD COLUMN event_sequence INTEGER')
                # Legacy rows are unqualified; preserve their actual insertion order.
                conn.execute("""
                    WITH ordered AS (
                        SELECT rowid AS native_rowid,
                               ROW_NUMBER() OVER (PARTITION BY negotiation_id ORDER BY rowid) AS sequence
                        FROM meeting_time_negotiation_events
                    )
                    UPDATE meeting_time_negotiation_events
                    SET event_sequence=(SELECT sequence FROM ordered WHERE native_rowid=meeting_time_negotiation_events.rowid)
                """)
            conn.executescript("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_meeting_native_event_sequence
                ON meeting_time_negotiation_events(negotiation_id, event_sequence);
                CREATE TRIGGER IF NOT EXISTS meeting_native_event_no_update
                BEFORE UPDATE ON meeting_time_negotiation_events
                BEGIN SELECT RAISE(ABORT, 'WORKFLOW_EVENT_HISTORY_IMMUTABLE'); END;
                CREATE TRIGGER IF NOT EXISTS meeting_native_event_no_delete
                BEFORE DELETE ON meeting_time_negotiation_events
                BEGIN SELECT RAISE(ABORT, 'WORKFLOW_EVENT_HISTORY_IMMUTABLE'); END;
            """)
            # Historical rows remain explicitly unbound and cannot issue receipts.
            current_columns = {row['name'] for row in conn.execute('PRAGMA table_info(meeting_time_negotiations)')}
            for name in ('organization_id', 'workflow_binding_json', 'workflow_binding_hash', 'actor_origin_json'):
                if name not in current_columns:
                    conn.execute(f'ALTER TABLE meeting_time_negotiations ADD COLUMN {name} TEXT')
            conn.executescript("""
                CREATE TRIGGER IF NOT EXISTS meeting_actor_origin_immutable
                BEFORE UPDATE OF actor_origin_json ON meeting_time_negotiations
                WHEN OLD.actor_origin_json IS NOT NEW.actor_origin_json
                BEGIN SELECT RAISE(ABORT, 'ACTOR_ORIGIN_IMMUTABLE'); END;
                CREATE TRIGGER IF NOT EXISTS meeting_workflow_binding_immutable
                BEFORE UPDATE OF organization_id, workspace_id, workflow_binding_json, workflow_binding_hash
                ON meeting_time_negotiations
                WHEN OLD.workflow_binding_json IS NOT NEW.workflow_binding_json
                  OR OLD.workflow_binding_hash IS NOT NEW.workflow_binding_hash
                  OR OLD.organization_id IS NOT NEW.organization_id
                  OR (OLD.workflow_binding_json IS NOT NULL AND OLD.workspace_id IS NOT NEW.workspace_id)
                BEGIN SELECT RAISE(ABORT, 'WORKFLOW_INSTANCE_REBINDING_FORBIDDEN'); END;
            """)
            conn.executescript(
                """
                DROP INDEX IF EXISTS idx_meeting_time_negotiations_scheduler_heal;
                CREATE INDEX IF NOT EXISTS idx_meeting_time_negotiations_workspace_status
                ON meeting_time_negotiations(workspace_id, status, updated_at);
                CREATE INDEX IF NOT EXISTS idx_meeting_time_negotiations_expiry
                ON meeting_time_negotiations(status, expires_at_utc);
                CREATE INDEX IF NOT EXISTS idx_meeting_time_negotiations_kanban_task
                ON meeting_time_negotiations(kanban_task_id);
                CREATE INDEX IF NOT EXISTS idx_meeting_time_negotiations_followup_status
                ON meeting_time_negotiations(followup_cron_status);
                CREATE INDEX IF NOT EXISTS idx_meeting_time_participants_followup
                ON meeting_time_negotiation_participants(
                    negotiation_id,
                    required_for_consent,
                    followup_count,
                    last_followup_at
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS meeting_time_negotiation_case_locks (
                    negotiation_id TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    lease_expires_at TEXT NOT NULL,
                    acquired_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(negotiation_id) REFERENCES meeting_time_negotiations(negotiation_id)
                        ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS meeting_time_negotiation_followup_crons (
                    owner_profile TEXT NOT NULL,
                    owner_idempotency_key TEXT NOT NULL DEFAULT '',
                    workspace_id TEXT NOT NULL,
                    negotiation_id TEXT NOT NULL,
                    cron_name TEXT NOT NULL,
                    cron_job_id TEXT,
                    status TEXT NOT NULL DEFAULT 'active',
                    acquired_at TEXT NOT NULL,
                    lease_expires_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (workspace_id, negotiation_id, cron_name),
                    FOREIGN KEY(negotiation_id) REFERENCES meeting_time_negotiations(negotiation_id)
                        ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_meeting_time_negotiation_followup_crons_status
                ON meeting_time_negotiation_followup_crons(workspace_id, status, lease_expires_at)
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_meeting_time_negotiation_followup_crons_owner
                ON meeting_time_negotiation_followup_crons(owner_profile, owner_idempotency_key)
                """
            )
            message_columns = {
                row["name"]
                for row in conn.execute(
                    "PRAGMA table_info(meeting_time_negotiation_messages)"
                ).fetchall()
            }
            if "kanban_comment_id" not in message_columns:
                conn.execute(
                    "ALTER TABLE meeting_time_negotiation_messages ADD COLUMN kanban_comment_id TEXT"
                )
            event_columns = {
                row["name"]
                for row in conn.execute(
                    "PRAGMA table_info(meeting_time_negotiation_events)"
                ).fetchall()
            }
            if "kanban_task_id" not in event_columns:
                conn.execute(
                    "ALTER TABLE meeting_time_negotiation_events ADD COLUMN kanban_task_id TEXT"
                )
            if "kanban_run_id" not in event_columns:
                conn.execute(
                    "ALTER TABLE meeting_time_negotiation_events ADD COLUMN kanban_run_id INTEGER"
                )
            conn.executescript(
                """
                CREATE INDEX IF NOT EXISTS idx_meeting_time_events_kanban
                ON meeting_time_negotiation_events(kanban_task_id, kanban_run_id);
                """
            )

    def _remove_negotiation_process_control_columns(
        self,
        conn: sqlite3.Connection,
        *,
        columns: set[str],
    ) -> None:
        retired = {
            "cron_job_id",
            "state_version",
            "case_lease_owner",
            "case_lease_expires_at",
            "scheduler_retry_count",
            "next_scheduler_retry_at",
            "scheduler_status",
        }
        if not retired.intersection(columns):
            return
        conn.executescript(
            """
            CREATE TABLE meeting_time_negotiations_new (
                negotiation_id TEXT PRIMARY KEY,
                monitor_id TEXT NOT NULL,
                workspace_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                event_revision_id TEXT NOT NULL,
                calendar_id TEXT NOT NULL,
                creator_user_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                declined_attendee_user_id TEXT,
                status TEXT NOT NULL CHECK (status IN (
                    'pending_decliner_input',
                    'collecting_votes',
                    'awaiting_requester_decision',
                    'consented',
                    'requester_decided',
                    'cancelled',
                    'expired',
                    'failed'
                )),
                current_round INTEGER NOT NULL CHECK (current_round >= 0),
                max_rounds INTEGER NOT NULL CHECK (max_rounds >= 1),
                duration_minutes INTEGER NOT NULL,
                timezone TEXT NOT NULL,
                original_start_time TEXT NOT NULL,
                original_end_time TEXT NOT NULL,
                selected_slot_json TEXT,
                creator_delivery_binding_json TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                last_agent_error TEXT,
                failure_reason TEXT CHECK (failure_reason IS NULL OR failure_reason IN (
                    'failed_config',
                    'failed_delivery',
                    'failed_calendar_update',
                    'stale_meeting_revision',
                    'unsafe_runtime_error'
                )),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                completed_at TEXT,
                terminal_authority TEXT,
                terminal_at TEXT,
                terminal_reason TEXT,
                terminal_event_revision_id TEXT,
                kanban_task_id TEXT,
                expires_at_utc TEXT NOT NULL,
                finalize_status TEXT NOT NULL DEFAULT 'not_started',
                finalize_attempt_id TEXT,
                followup_cron_job_id TEXT,
                followup_cron_status TEXT NOT NULL DEFAULT 'not_created',
                followup_cron_last_tick_at TEXT,
                followup_cron_failure_count INTEGER NOT NULL DEFAULT 0,
                next_followup_at TEXT,
                trigger_attendee_user_ids_json TEXT NOT NULL,
                UNIQUE(monitor_id, event_revision_id),
                FOREIGN KEY(monitor_id) REFERENCES meeting_rsvp_monitors(monitor_id)
            );
            INSERT INTO meeting_time_negotiations_new(
                negotiation_id, monitor_id, workspace_id, event_id,
                event_revision_id, calendar_id, creator_user_id,
                session_id, declined_attendee_user_id, status, current_round, max_rounds,
                duration_minutes, timezone, original_start_time,
                original_end_time, selected_slot_json,
                creator_delivery_binding_json, payload_json,
                last_agent_error, failure_reason, created_at, updated_at,
                completed_at,
                terminal_authority, terminal_at, terminal_reason, terminal_event_revision_id,
                kanban_task_id, followup_cron_job_id, followup_cron_status,
                followup_cron_last_tick_at, followup_cron_failure_count, next_followup_at,
                expires_at_utc, finalize_status,
                finalize_attempt_id, trigger_attendee_user_ids_json
            )
            SELECT
                negotiation_id, monitor_id, workspace_id, event_id,
                event_revision_id, calendar_id, creator_user_id,
                COALESCE(session_id, ''),
                declined_attendee_user_id, status, current_round, max_rounds,
                duration_minutes, timezone, original_start_time,
                original_end_time, selected_slot_json,
                creator_delivery_binding_json, payload_json,
                last_agent_error, failure_reason, created_at, updated_at,
                completed_at,
                terminal_authority, terminal_at, terminal_reason, terminal_event_revision_id,
                kanban_task_id,
                NULL AS followup_cron_job_id,
                COALESCE(followup_cron_status, 'not_created'),
                followup_cron_last_tick_at, COALESCE(followup_cron_failure_count, 0),
                next_followup_at,
                expires_at_utc, finalize_status,
                finalize_attempt_id, trigger_attendee_user_ids_json
            FROM meeting_time_negotiations;
            DROP TABLE meeting_time_negotiations;
            ALTER TABLE meeting_time_negotiations_new RENAME TO meeting_time_negotiations;
            """
        )

    def start_monitor(self, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        monitor_id = _monitor_id(
            payload["workspace_id"],
            payload["event_id"],
            payload["event_revision_id"],
        )
        with self._connect() as conn:
            existing = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_rsvp_monitors WHERE monitor_id=?", 'SELECT * FROM meeting_rsvp_monitors WHERE monitor_id=%s'),
                (monitor_id,),
            ).fetchone()
            if existing is not None:
                return dict(existing)
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_monitors
                SET status='replaced', updated_at=?
                WHERE workspace_id=? AND event_id=? AND status IN ('active', 'pending_start', 'error', 'failed')
                """, """
                UPDATE meeting_rsvp_monitors
                SET status='replaced', updated_at=%s
                WHERE workspace_id=%s AND event_id=%s AND status IN ('active', 'pending_start', 'error', 'failed')
                """),
                (now, payload["workspace_id"], payload["event_id"]),
            )
            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_rsvp_monitors(
                    monitor_id, workspace_id, creator_user_id, platform, event_id,
                    event_revision_id, calendar_id, cron_job_id,
                    creator_delivery_binding_json, status, created_at, updated_at,
                    payload_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, 'pending_start', ?, ?, ?)
                """, """
                INSERT INTO meeting_rsvp_monitors(
                    monitor_id, workspace_id, creator_user_id, platform, event_id,
                    event_revision_id, calendar_id, cron_job_id,
                    creator_delivery_binding_json, status, created_at, updated_at,
                    payload_json
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, NULL, %s, 'pending_start', %s, %s, %s)
                """),
                (
                    monitor_id,
                    payload["workspace_id"],
                    payload["creator_user_id"],
                    "weixin_pc" if payload.get("platform") == "weixin_pc" else "feishu",
                    payload["event_id"],
                    payload["event_revision_id"],
                    payload["calendar_id"],
                    _json(payload["creator_delivery_binding"]),
                    now,
                    now,
                    _json(payload),
                ),
            )
            for attendee in payload.get("attendees") or []:
                user_id = str(attendee.get("user_id") or "").strip()
                if not user_id:
                    continue
                conn.execute(
                    hosted.sql_query("""
                    INSERT OR REPLACE INTO meeting_rsvp_attendees(
                        monitor_id, attendee_user_id, message_user_id, display_name,
                        response_status, delivery_status
                    )
                    VALUES (?, ?, ?, ?, 'unknown', 'ready')
                    """, """
                    INSERT INTO meeting_rsvp_attendees(
                        monitor_id, attendee_user_id, message_user_id, display_name,
                        response_status, delivery_status
                    )
                    VALUES (%s, %s, %s, %s, 'unknown', 'ready') ON CONFLICT (monitor_id,attendee_user_id) DO UPDATE SET message_user_id=excluded.message_user_id,display_name=excluded.display_name,response_status=excluded.response_status,last_response_at=excluded.last_response_at,last_followup_at=excluded.last_followup_at,followup_count=excluded.followup_count,delivery_status=excluded.delivery_status,escalated_at=excluded.escalated_at,negotiation_status=excluded.negotiation_status,negotiation_id=excluded.negotiation_id"""),
                    (
                        monitor_id,
                        user_id,
                        str(attendee.get("message_user_id") or ""),
                        str(attendee.get("display_name") or ""),
                    ),
                )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_rsvp_monitors WHERE monitor_id=?", 'SELECT * FROM meeting_rsvp_monitors WHERE monitor_id=%s'),
                (monitor_id,),
            ).fetchone()
        return dict(row) if row is not None else self.get_monitor(monitor_id)

    def get_monitor(self, monitor_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_rsvp_monitors WHERE monitor_id=?", 'SELECT * FROM meeting_rsvp_monitors WHERE monitor_id=%s'),
                (monitor_id,),
            ).fetchone()
        if row is None:
            raise KeyError(monitor_id)
        return dict(row)

    def attach_cron_job(self, monitor_id: str, cron_job_id: str) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_monitors
                SET cron_job_id=?, status='active', last_start_error=NULL, updated_at=?
                WHERE monitor_id=?
                """, """
                UPDATE meeting_rsvp_monitors
                SET cron_job_id=%s, status='active', last_start_error=NULL, updated_at=%s
                WHERE monitor_id=%s
                """),
                (cron_job_id, now, monitor_id),
            )
        return self.get_monitor(monitor_id)

    def mark_monitor_start_failed(
        self, monitor_id: str, *, detail: str
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_monitors
                SET status='pending_start', last_start_error=?, updated_at=?
                WHERE monitor_id=?
                """, """
                UPDATE meeting_rsvp_monitors
                SET status='pending_start', last_start_error=%s, updated_at=%s
                WHERE monitor_id=%s
                """),
                (detail, now, monitor_id),
            )
        return self.get_monitor(monitor_id)

    def mark_monitor_complete(self, monitor_id: str) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_monitors
                SET status='complete', completed_at=?, updated_at=?
                WHERE monitor_id=?
                """, """
                UPDATE meeting_rsvp_monitors
                SET status='complete', completed_at=%s, updated_at=%s
                WHERE monitor_id=%s
                """),
                (now, now, monitor_id),
            )
        return self.get_monitor(monitor_id)

    def mark_monitor_negotiating(
        self, monitor_id: str, *, negotiation_id: str
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_monitors
                SET status='negotiating',
                    completed_at=COALESCE(completed_at, ?),
                    last_start_error=?,
                    updated_at=?
                WHERE monitor_id=?
                """, """
                UPDATE meeting_rsvp_monitors
                SET status='negotiating',
                    completed_at=COALESCE(completed_at, %s),
                    last_start_error=%s,
                    updated_at=%s
                WHERE monitor_id=%s
                """),
                (now, f"negotiation_started:{negotiation_id}", now, monitor_id),
            )
        return self.get_monitor(monitor_id)

    def mark_monitor_cancelled(
        self, monitor_id: str, *, detail: str | None = None
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_monitors
                SET status='cancelled',
                    completed_at=COALESCE(completed_at, ?),
                    last_start_error=?,
                    updated_at=?
                WHERE monitor_id=?
                """, """
                UPDATE meeting_rsvp_monitors
                SET status='cancelled',
                    completed_at=COALESCE(completed_at, %s),
                    last_start_error=%s,
                    updated_at=%s
                WHERE monitor_id=%s
                """),
                (now, detail, now, monitor_id),
            )
        return self.get_monitor(monitor_id)

    def mark_monitor_failed(self, monitor_id: str, *, detail: str) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_monitors
                SET status='failed',
                    completed_at=COALESCE(completed_at, ?),
                    last_start_error=?,
                    updated_at=?
                WHERE monitor_id=?
                """, """
                UPDATE meeting_rsvp_monitors
                SET status='failed',
                    completed_at=COALESCE(completed_at, %s),
                    last_start_error=%s,
                    updated_at=%s
                WHERE monitor_id=%s
                """),
                (now, detail, now, monitor_id),
            )
        return self.get_monitor(monitor_id)

    def _normalize_rsvp_status(self, value: Any) -> str:
        status = str(value or "unknown").strip().lower()
        if status in {"accept", "accepted"}:
            return "accepted"
        if status in {"decline", "declined"}:
            return "declined"
        if status in {"tentative", "maybe"}:
            return "tentative"
        if status in {"needs_action", "needsaction", "pending", "none", "null"}:
            return "needs_action"
        if status in ALL_RSVP_STATUSES:
            return status
        return "unknown"

    def update_attendee_statuses(
        self,
        monitor_id: str,
        live_attendees: list[dict[str, Any]],
    ) -> dict[str, int]:
        now = utc_now_iso()
        counts = {status: 0 for status in sorted(ALL_RSVP_STATUSES)}
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_monitors
                SET last_checked_at=?, updated_at=?
                WHERE monitor_id=?
                """, """
                UPDATE meeting_rsvp_monitors
                SET last_checked_at=%s, updated_at=%s
                WHERE monitor_id=%s
                """),
                (now, now, monitor_id),
            )
            for item in live_attendees:
                attendee_user_id = str(
                    item.get("user_id") or item.get("attendee_user_id") or ""
                ).strip()
                if not attendee_user_id:
                    continue
                status = self._normalize_rsvp_status(item.get("response_status"))
                counts[status] += 1
                last_response_at = now if status in TERMINAL_RSVP_STATUSES else None
                conn.execute(
                    hosted.sql_query("""
                    UPDATE meeting_rsvp_attendees
                    SET response_status=?,
                        message_user_id=COALESCE(NULLIF(?, ''), message_user_id),
                        display_name=COALESCE(NULLIF(?, ''), display_name),
                        last_response_at=COALESCE(?, last_response_at)
                    WHERE monitor_id=? AND attendee_user_id=?
                    """, """
                    UPDATE meeting_rsvp_attendees
                    SET response_status=%s,
                        message_user_id=COALESCE(NULLIF(%s, ''), message_user_id),
                        display_name=COALESCE(NULLIF(%s, ''), display_name),
                        last_response_at=COALESCE(%s, last_response_at)
                    WHERE monitor_id=%s AND attendee_user_id=%s
                    """),
                    (
                        status,
                        str(item.get("message_user_id") or ""),
                        str(item.get("display_name") or ""),
                        last_response_at,
                        monitor_id,
                        attendee_user_id,
                    ),
                )
        return counts

    def get_attendee(self, monitor_id: str, attendee_user_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=? AND attendee_user_id=?
                """, """
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=%s AND attendee_user_id=%s
                """),
                (monitor_id, attendee_user_id),
            ).fetchone()
        if row is None:
            raise KeyError(f"{monitor_id}:{attendee_user_id}")
        return dict(row)

    def list_attendees(self, monitor_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=?
                ORDER BY attendee_user_id
                """, """
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=%s
                ORDER BY attendee_user_id
                """),
                (monitor_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_pending_followup_attendees(self, monitor_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=?
                  AND response_status IN ('needs_action', 'unknown')
                  AND delivery_status != 'escalated'
                ORDER BY attendee_user_id
                """, """
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=%s
                  AND response_status IN ('needs_action', 'unknown')
                  AND delivery_status != 'escalated'
                ORDER BY attendee_user_id
                """),
                (monitor_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def record_followup_attempt(
        self,
        monitor_id: str,
        *,
        attendee_user_id: str,
        channel: str,
        target_id: str,
        status: str,
        message_id: str | None,
        error_detail: str | None,
    ) -> dict[str, Any]:
        del target_id
        now = utc_now_iso()
        followup_id = f"fu_{uuid.uuid4().hex}"
        attendee = self.get_attendee(monitor_id, attendee_user_id)
        round_number = int(attendee["followup_count"] or 0) + 1
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_rsvp_followups(
                    followup_id, monitor_id, attendee_user_id, round_number,
                    status, message_channel, message_id, error_detail,
                    created_at, sent_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, """
                INSERT INTO meeting_rsvp_followups(
                    followup_id, monitor_id, attendee_user_id, round_number,
                    status, message_channel, message_id, error_detail,
                    created_at, sent_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """),
                (
                    followup_id,
                    monitor_id,
                    attendee_user_id,
                    round_number,
                    status,
                    channel,
                    message_id,
                    error_detail,
                    now,
                    now if status == "sent" else None,
                ),
            )
            if status == "sent":
                conn.execute(
                    hosted.sql_query("""
                    UPDATE meeting_rsvp_attendees
                    SET followup_count=followup_count + 1,
                        last_followup_at=?
                    WHERE monitor_id=? AND attendee_user_id=?
                    """, """
                    UPDATE meeting_rsvp_attendees
                    SET followup_count=followup_count + 1,
                        last_followup_at=%s
                    WHERE monitor_id=%s AND attendee_user_id=%s
                    """),
                    (now, monitor_id, attendee_user_id),
                )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_rsvp_followups WHERE followup_id=?", 'SELECT * FROM meeting_rsvp_followups WHERE followup_id=%s'),
                (followup_id,),
            ).fetchone()
        return dict(row)

    def mark_attendee_escalated(
        self,
        monitor_id: str,
        *,
        attendee_user_id: str,
        creator_user_id: str,
        reason: str,
        delivery_task_id: str,
        status: str = "pending",
    ) -> dict[str, Any]:
        if status not in {"pending", "sent", "failed"}:
            raise ValueError("invalid escalation status")
        now = utc_now_iso()
        escalation_id = f"esc_{uuid.uuid4().hex}"
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_attendees
                SET delivery_status='escalated', escalated_at=?
                WHERE monitor_id=? AND attendee_user_id=?
                """, """
                UPDATE meeting_rsvp_attendees
                SET delivery_status='escalated', escalated_at=%s
                WHERE monitor_id=%s AND attendee_user_id=%s
                """),
                (now, monitor_id, attendee_user_id),
            )
            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_rsvp_escalations(
                    escalation_id, monitor_id, attendee_user_id, creator_user_id,
                    reason, delivery_task_id, status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, """
                INSERT INTO meeting_rsvp_escalations(
                    escalation_id, monitor_id, attendee_user_id, creator_user_id,
                    reason, delivery_task_id, status, created_at, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """),
                (
                    escalation_id,
                    monitor_id,
                    attendee_user_id,
                    creator_user_id,
                    reason,
                    delivery_task_id,
                    status,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_rsvp_escalations WHERE escalation_id=?", 'SELECT * FROM meeting_rsvp_escalations WHERE escalation_id=%s'),
                (escalation_id,),
            ).fetchone()
        return dict(row)

    def mark_escalations_for_delivery_task(
        self,
        delivery_task_id: str,
        *,
        status: str,
    ) -> int:
        if status not in {"pending", "sent", "failed"}:
            raise ValueError("invalid escalation status")
        now = utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_escalations
                SET status=?, updated_at=?
                WHERE delivery_task_id=?
                """, """
                UPDATE meeting_rsvp_escalations
                SET status=%s, updated_at=%s
                WHERE delivery_task_id=%s
                """),
                (status, now, delivery_task_id),
            )
        return int(cursor.rowcount or 0)

    def create_delivery_task(
        self,
        *,
        monitor_id: str,
        task_type: str,
        target_user_id: str,
        delivery_binding: dict[str, Any],
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        monitor = self.get_monitor(monitor_id)
        now = utc_now_iso()
        task_id = f"dt_{uuid.uuid4().hex}"
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_rsvp_delivery_tasks(
                    delivery_task_id, monitor_id, workspace_id, task_type,
                    target_user_id, delivery_binding_json, payload_json,
                    status, attempt_count, next_attempt_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', 0, ?, ?, ?)
                """, """
                INSERT INTO meeting_rsvp_delivery_tasks(
                    delivery_task_id, monitor_id, workspace_id, task_type,
                    target_user_id, delivery_binding_json, payload_json,
                    status, attempt_count, next_attempt_at, created_at, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending', 0, %s, %s, %s)
                """),
                (
                    task_id,
                    monitor_id,
                    monitor["workspace_id"],
                    task_type,
                    target_user_id,
                    _json(delivery_binding),
                    _json(payload),
                    now,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_delivery_tasks
                WHERE delivery_task_id=?
                """, """
                SELECT * FROM meeting_rsvp_delivery_tasks
                WHERE delivery_task_id=%s
                """),
                (task_id,),
            ).fetchone()
        return dict(row) if row is not None else self.get_delivery_task(task_id)

    def get_delivery_task(self, delivery_task_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_delivery_tasks
                WHERE delivery_task_id=?
                """, """
                SELECT * FROM meeting_rsvp_delivery_tasks
                WHERE delivery_task_id=%s
                """),
                (delivery_task_id,),
            ).fetchone()
        if row is None:
            raise KeyError(delivery_task_id)
        return dict(row)

    def mark_delivery_task_failed(
        self,
        delivery_task_id: str,
        *,
        retryable: bool,
        detail: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        next_attempt_at = (
            (datetime.now(timezone.utc) + timedelta(minutes=2))
            .isoformat()
            .replace("+00:00", "Z")
            if retryable
            else None
        )
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_delivery_tasks
                SET status=?, result_detail=?, next_attempt_at=?, updated_at=?
                WHERE delivery_task_id=?
                """, """
                UPDATE meeting_rsvp_delivery_tasks
                SET status=%s, result_detail=%s, next_attempt_at=%s, updated_at=%s
                WHERE delivery_task_id=%s
                """),
                (
                    "failed_retryable" if retryable else "failed_permanent",
                    detail,
                    next_attempt_at,
                    now,
                    delivery_task_id,
                ),
            )
        return self.get_delivery_task(delivery_task_id)

    def mark_delivery_task_sent(
        self, delivery_task_id: str, *, detail: str
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_delivery_tasks
                SET status='sent',
                    attempt_count=attempt_count + 1,
                    result_detail=?,
                    next_attempt_at=NULL,
                    updated_at=?
                WHERE delivery_task_id=?
                """, """
                UPDATE meeting_rsvp_delivery_tasks
                SET status='sent',
                    attempt_count=attempt_count + 1,
                    result_detail=%s,
                    next_attempt_at=NULL,
                    updated_at=%s
                WHERE delivery_task_id=%s
                """),
                (detail, now, delivery_task_id),
            )
        return self.get_delivery_task(delivery_task_id)

    def mark_delivery_task_attempt_failed(
        self,
        delivery_task_id: str,
        *,
        retryable: bool,
        detail: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        next_attempt_at = (
            (datetime.now(timezone.utc) + timedelta(minutes=2))
            .isoformat()
            .replace("+00:00", "Z")
            if retryable
            else None
        )
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_delivery_tasks
                SET status=?,
                    attempt_count=attempt_count + 1,
                    result_detail=?,
                    next_attempt_at=?,
                    updated_at=?
                WHERE delivery_task_id=?
                """, """
                UPDATE meeting_rsvp_delivery_tasks
                SET status=%s,
                    attempt_count=attempt_count + 1,
                    result_detail=%s,
                    next_attempt_at=%s,
                    updated_at=%s
                WHERE delivery_task_id=%s
                """),
                (
                    "failed_retryable" if retryable else "failed_permanent",
                    detail,
                    next_attempt_at,
                    now,
                    delivery_task_id,
                ),
            )
        return self.get_delivery_task(delivery_task_id)

    def requeue_delivery_task(
        self, delivery_task_id: str, *, reason: str
    ) -> dict[str, Any]:
        task = self.get_delivery_task(delivery_task_id)
        if task["status"] not in {"failed_retryable", "failed_permanent"}:
            raise ValueError("only failed delivery tasks can be requeued")
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_delivery_tasks
                SET status='pending', next_attempt_at=?, result_detail=?, updated_at=?
                WHERE delivery_task_id=?
                """, """
                UPDATE meeting_rsvp_delivery_tasks
                SET status='pending', next_attempt_at=%s, result_detail=%s, updated_at=%s
                WHERE delivery_task_id=%s
                """),
                (now, reason, now, delivery_task_id),
            )
        return self.get_delivery_task(delivery_task_id)

    def list_due_delivery_tasks(
        self, *, workspace_id: str, limit: int
    ) -> list[dict[str, Any]]:
        now = utc_now_iso()
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_delivery_tasks
                WHERE workspace_id=?
                  AND status IN ('pending', 'failed_retryable')
                  AND (next_attempt_at IS NULL OR next_attempt_at <= ?)
                ORDER BY created_at
                LIMIT ?
                """, """
                SELECT * FROM meeting_rsvp_delivery_tasks
                WHERE workspace_id=%s
                  AND status IN ('pending', 'failed_retryable')
                  AND (next_attempt_at IS NULL OR next_attempt_at <= %s)
                ORDER BY created_at
                LIMIT %s
                """),
                (workspace_id, now, int(limit)),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_non_terminal_delivery_tasks(
        self,
        *,
        workspace_id: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_delivery_tasks
                WHERE workspace_id=?
                  AND status IN ('pending', 'failed_retryable')
                ORDER BY created_at
                LIMIT ?
                """, """
                SELECT * FROM meeting_rsvp_delivery_tasks
                WHERE workspace_id=%s
                  AND status IN ('pending', 'failed_retryable')
                ORDER BY created_at
                LIMIT %s
                """),
                (workspace_id, int(limit)),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_delivery_retry_scheduler_unavailable(
        self,
        *,
        workspace_id: str,
        detail: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_rsvp_workspace_state(
                    workspace_id,
                    delivery_retry_scheduler_status,
                    delivery_retry_scheduler_detail,
                    updated_at
                )
                VALUES (?, 'unavailable', ?, ?)
                ON CONFLICT(workspace_id) DO UPDATE SET
                    delivery_retry_scheduler_status='unavailable',
                    delivery_retry_scheduler_detail=excluded.delivery_retry_scheduler_detail,
                    updated_at=excluded.updated_at
                """, """
                INSERT INTO meeting_rsvp_workspace_state(
                    workspace_id,
                    delivery_retry_scheduler_status,
                    delivery_retry_scheduler_detail,
                    updated_at
                )
                VALUES (%s, 'unavailable', %s, %s)
                ON CONFLICT(workspace_id) DO UPDATE SET
                    delivery_retry_scheduler_status='unavailable',
                    delivery_retry_scheduler_detail=excluded.delivery_retry_scheduler_detail,
                    updated_at=excluded.updated_at
                """),
                (workspace_id, detail, now),
            )
        return self.get_workspace_state(workspace_id)

    def get_workspace_state(self, workspace_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_workspace_state
                WHERE workspace_id=?
                """, """
                SELECT * FROM meeting_rsvp_workspace_state
                WHERE workspace_id=%s
                """),
                (workspace_id,),
            ).fetchone()
        if row is None:
            return {
                "workspace_id": workspace_id,
                "delivery_retry_scheduler_status": "ok",
                "delivery_retry_scheduler_detail": None,
                "max_followups": DEFAULT_MAX_FOLLOWUPS,
                "updated_at": None,
            }
        record = dict(row)
        try:
            max_followups = int(record.get("max_followups") or DEFAULT_MAX_FOLLOWUPS)
        except (TypeError, ValueError):
            max_followups = DEFAULT_MAX_FOLLOWUPS
        record["max_followups"] = max(1, max_followups)
        return record

    def update_workspace_settings(
        self,
        workspace_id: str,
        *,
        max_followups: int,
    ) -> dict[str, Any]:
        if max_followups < 1:
            raise ValueError("max_followups must be at least 1")
        if max_followups > 20:
            raise ValueError("max_followups must be at most 20")
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_rsvp_workspace_state(
                    workspace_id,
                    delivery_retry_scheduler_status,
                    delivery_retry_scheduler_detail,
                    max_followups,
                    updated_at
                )
                VALUES (?, 'ok', NULL, ?, ?)
                ON CONFLICT(workspace_id) DO UPDATE SET
                    max_followups=excluded.max_followups,
                    updated_at=excluded.updated_at
                """, """
                INSERT INTO meeting_rsvp_workspace_state(
                    workspace_id,
                    delivery_retry_scheduler_status,
                    delivery_retry_scheduler_detail,
                    max_followups,
                    updated_at
                )
                VALUES (%s, 'ok', NULL, %s, %s)
                ON CONFLICT(workspace_id) DO UPDATE SET
                    max_followups=excluded.max_followups,
                    updated_at=excluded.updated_at
                """),
                (workspace_id, max_followups, now),
            )
        return self.get_workspace_state(workspace_id)

    def _record_negotiation_event(
        self,
        conn: sqlite3.Connection,
        *,
        negotiation_id: str,
        event_type: str,
        actor_type: str,
        actor_id: str,
        payload: dict[str, Any],
        prior_state: str | None = None,
        next_state: str | None = None,
        prior_state_version: int | None = None,
        next_state_version: int | None = None,
        kanban_task_id: str | None = None,
        kanban_run_id: int | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        event_sequence = conn.execute(
            hosted.sql_query('SELECT COALESCE(MAX(event_sequence), 0) + 1 FROM meeting_time_negotiation_events WHERE negotiation_id=?', 'SELECT COALESCE(MAX(event_sequence), 0) + 1 FROM meeting_time_negotiation_events WHERE negotiation_id=%s'),
            (negotiation_id,),
        ).fetchone()[0]
        case = conn.execute(hosted.sql_query('SELECT organization_id,workspace_id,workflow_binding_json,workflow_binding_hash FROM meeting_time_negotiations WHERE negotiation_id=?', 'SELECT organization_id,workspace_id,workflow_binding_json,workflow_binding_hash FROM meeting_time_negotiations WHERE negotiation_id=%s'), (negotiation_id,)).fetchone()
        if case and case['workflow_binding_json']:
            from contracts.workflow_execution import hash_value, verify_meeting_binding
            binding = json.loads(case['workflow_binding_json'])
            verify_meeting_binding(binding, organization_id=case['organization_id'],workspace_id=case['workspace_id'])
            if hash_value(binding) != case['workflow_binding_hash']:
                raise ValueError('WORKFLOW_INSTANCE_BINDING_HASH_MISMATCH')
            payload = {**payload, 'workflowBindingHash':case['workflow_binding_hash'], 'organizationId':case['organization_id'], 'workspaceId':case['workspace_id']}
            node = {
                'CASE_CREATED':'ensure_negotiation_case',
                'SLOT_PROPOSED':'collect_candidate_slots',
                'VOTE_RECORDED':'collect_votes',
                'RESPONSIBILITY_WAITING':'wait_followup',
                'RESPONSIBILITY_WAKE_ACCEPTED':'wait_followup',
                'FOLLOWUP_RSVP_POLLED':'poll_rsvp',
                'CALENDAR_UPDATE_STARTED':'finalize_meeting',
                'CALENDAR_UPDATE_FAILED':'finalize_meeting',
                'CALENDAR_UPDATE_SUCCEEDED':'finalize_meeting',
            }.get(event_type)
            planning_v2 = 'form_decision_frontier' in {op['nodeRef'] for op in binding['execution']['operators']}
            if planning_v2:
                node = {'DECISION_FRONTIER_COMPUTED': 'form_decision_frontier',
                        'INFORMATION_ACTION_SELECTED': 'evaluate_information_value',
                        'DECISION_FRONTIER_PRESENTED': 'evaluate_information_value'}.get(event_type, node)
            if node:
                if node not in {op['nodeRef'] for op in binding['execution']['operators']}:
                    raise ValueError('WORKFLOW_EXECUTION_BINDING_UNAVAILABLE')
                payload = {
                    **payload,
                    'nodeRef':node,
                    'nodeStatus':{
                        'RESPONSIBILITY_WAITING':'waiting',
                        'RESPONSIBILITY_WAKE_ACCEPTED':'completed',
                        'CALENDAR_UPDATE_STARTED':'running',
                        'CALENDAR_UPDATE_FAILED':'failed',
                    }.get(event_type,'completed'),
                }
            transition = {
                'CASE_CREATED': ('event_to_case','observe_meeting_event','ensure_negotiation_case',None,'completed'),
                'SLOT_PROPOSED': ('slots_to_votes','collect_candidate_slots','collect_votes',None,'waiting'),
                'VOTE_RECORDED': ('votes_to_authority','collect_votes','evaluate_terminal_authority','vote_or_rsvp_state_changed','ready'),
                'RESPONSIBILITY_WAKE_ACCEPTED': ('wait_to_poll','wait_followup','poll_rsvp','wake_signal_accepted','ready'),
                'FOLLOWUP_RSVP_POLLED': ('poll_to_slots','poll_rsvp','collect_candidate_slots',None,'ready'),
            }.get(event_type)
            if planning_v2:
                if event_type == 'VOTE_RECORDED':
                    transition = ('votes_to_frontier', 'collect_votes', 'form_decision_frontier', 'vote_or_rsvp_state_changed', 'ready')
                elif event_type == 'DECISION_FRONTIER_COMPUTED':
                    transition = ('frontier_to_information', 'form_decision_frontier', 'evaluate_information_value', None, 'ready')
                elif event_type == 'DECISION_FRONTIER_PRESENTED':
                    transition = ('information_to_authority', 'evaluate_information_value', 'evaluate_terminal_authority', 'frontier_ready', 'ready')
                elif event_type == 'INFORMATION_ACTION_SELECTED' and payload.get('sufficient_progress_disposition') == 'CONTINUE_INFORMATION':
                    transition = ('information_to_wait', 'evaluate_information_value', 'wait_followup', 'evidence_needed', 'waiting')
            if transition:
                edge_ref, source, target, condition, target_status = transition
                controller = next((c for c in binding['execution']['controllers'] if c['edgeRef'] == edge_ref),None)
                if not controller:
                    if event_type in {'RESPONSIBILITY_WAKE_ACCEPTED','FOLLOWUP_RSVP_POLLED'}:
                        transition = None
                    else:
                        raise ValueError('WORKFLOW_EXECUTION_CONTROLLER_UNAVAILABLE')
                elif (
                    controller['sourceRef'] != source
                    or controller['targetRef'] != target
                    or controller.get('conditionRef') != condition
                ):
                    raise ValueError('WORKFLOW_EXECUTION_CONTROLLER_UNAVAILABLE')
                if transition is not None:
                    payload = {
                        **payload,
                        'nodeRef':source,
                        'nodeStatus':'completed',
                        'controllerRef':edge_ref,
                        'targetRef':target,
                        'targetStatus':target_status,
                        'conditionRef':condition,
                        'conditionSatisfied':True,
                        'transitionOutcome':'selected',
                    }
        payload_json = _json(payload)
        payload_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        event_id = _hash_id(
            "nevt",
            [
                "meeting_time_negotiation_event:v1",
                negotiation_id,
                event_type,
                actor_type,
                actor_id,
                payload_hash,
                now,
                str(event_sequence),
            ],
            length=32,
        )
        conn.execute(
            hosted.sql_query("""
            INSERT INTO meeting_time_negotiation_events(
                event_id, negotiation_id, event_type, actor_type, actor_id,
                prior_state, next_state, prior_state_version, next_state_version,
                kanban_task_id, kanban_run_id, payload_hash, payload_json, created_at, event_sequence
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, """
            INSERT INTO meeting_time_negotiation_events(
                event_id, negotiation_id, event_type, actor_type, actor_id,
                prior_state, next_state, prior_state_version, next_state_version,
                kanban_task_id, kanban_run_id, payload_hash, payload_json, created_at, event_sequence
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """),
            (
                event_id,
                negotiation_id,
                event_type,
                actor_type,
                actor_id,
                prior_state,
                next_state,
                prior_state_version,
                next_state_version,
                kanban_task_id,
                kanban_run_id,
                payload_hash,
                payload_json,
                now,
                event_sequence,
            ),
        )
        row = conn.execute(
            hosted.sql_query("SELECT * FROM meeting_time_negotiation_events WHERE event_id=?", 'SELECT * FROM meeting_time_negotiation_events WHERE event_id=%s'),
            (event_id,),
        ).fetchone()
        return dict(row)

    def record_negotiation_event(
        self,
        *,
        negotiation_id: str,
        event_type: str,
        actor_type: str,
        actor_id: str,
        payload: dict[str, Any],
        prior_state: str | None = None,
        next_state: str | None = None,
        prior_state_version: int | None = None,
        next_state_version: int | None = None,
        kanban_task_id: str | None = None,
        kanban_run_id: int | None = None,
    ) -> dict[str, Any]:
        if event_type == 'SEMANTIC_BASIS_CONSUMED':
            raise ValueError('CONTINUATION_PRODUCER_READ_REQUIRED')
        with self._connect() as conn:
            hosted.begin_write(conn)
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            if row is None:
                raise KeyError(negotiation_id)
            return self._record_negotiation_event(
                conn,
                negotiation_id=negotiation_id,
                event_type=event_type,
                actor_type=actor_type,
                actor_id=actor_id,
                payload=payload,
                prior_state=prior_state,
                next_state=next_state,
                prior_state_version=prior_state_version,
                next_state_version=next_state_version,
                kanban_task_id=kanban_task_id,
                kanban_run_id=kanban_run_id,
            )

    def decision_planning_basis(self, negotiation_id: str, *, connection=None):
        """Reconstruct proposal inputs from the domain store in one read transaction."""
        from .decision_planning import MeetingDecisionPlanningBasis
        if connection is None:
            with self._connect() as conn:
                conn.execute('BEGIN')
                return self.decision_planning_basis(negotiation_id, connection=conn)
        conn = connection
        row = conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?', 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'), (negotiation_id,)).fetchone()
        if row is None:
            raise KeyError(negotiation_id)
        case = dict(row)
        participants = [dict(r) for r in conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiation_participants WHERE negotiation_id=? ORDER BY attendee_user_id', 'SELECT * FROM meeting_time_negotiation_participants WHERE negotiation_id=%s ORDER BY attendee_user_id'), (negotiation_id,))]
        slots = [dict(r) for r in conn.execute(hosted.sql_query("SELECT * FROM meeting_time_candidate_slots WHERE negotiation_id=? AND status!='superseded' ORDER BY slot_id", "SELECT * FROM meeting_time_candidate_slots WHERE negotiation_id=%s AND status!='superseded' ORDER BY slot_id"), (negotiation_id,))]
        votes = [dict(r) for r in conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiation_votes WHERE negotiation_id=? ORDER BY created_at, vote_id', 'SELECT * FROM meeting_time_negotiation_votes WHERE negotiation_id=%s ORDER BY created_at, vote_id'), (negotiation_id,))]
        rsvps = {r['attendee_user_id']: r['response_status'] for r in conn.execute(hosted.sql_query('SELECT * FROM meeting_rsvp_attendees WHERE monitor_id=?', 'SELECT * FROM meeting_rsvp_attendees WHERE monitor_id=%s'), (case['monitor_id'],))}
        events = [dict(r) for r in conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiation_events WHERE negotiation_id=? ORDER BY event_sequence', 'SELECT * FROM meeting_time_negotiation_events WHERE negotiation_id=%s ORDER BY event_sequence'), (negotiation_id,))]
        settings = conn.execute(hosted.sql_query('SELECT max_followups FROM meeting_rsvp_workspace_state WHERE workspace_id=?', 'SELECT max_followups FROM meeting_rsvp_workspace_state WHERE workspace_id=%s'), (case['workspace_id'],)).fetchone()
        states = {}
        for p in participants:
            states['original', p['attendee_user_id']] = {'accepted': 'AVAILABLE', 'declined': 'UNAVAILABLE'}.get(rsvps.get(p['attendee_user_id']), 'UNKNOWN')
        for event in events:
            if event['event_type'] == 'ORIGINAL_AVAILABILITY_RECORDED':
                fact = json.loads(event['payload_json'])
                states['original', fact['participant_id']] = fact['availability']
        for slot in slots:
            states[slot['slot_id'], slot['proposed_by_user_id']] = 'AVAILABLE'
        for vote in votes:
            states[vote['slot_id'], vote['attendee_user_id']] = {'yes': 'AVAILABLE', 'no': 'UNAVAILABLE', 'propose_alternative': 'UNAVAILABLE'}.get(vote['vote'], 'UNKNOWN')
        payload = json.loads(case['payload_json'] or '{}')
        return MeetingDecisionPlanningBasis(negotiation_id=negotiation_id,
            event_revision_id=case['event_revision_id'],
            original_slot={'slot_id': 'original', 'start_time': case['original_start_time'], 'end_time': case['original_end_time']},
            participants=tuple(participants), candidate_slots=tuple(slots),
            availability=tuple({'slot_id': s, 'attendee_user_id': p, 'status': v} for (s, p), v in sorted(states.items())),
            followup_counts=tuple((p['attendee_user_id'], int(p.get('followup_count') or 0)) for p in participants if p['role'] != 'requester'),
            max_followups=int(settings['max_followups']) if settings else DEFAULT_MAX_FOLLOWUPS,
            meeting_necessity=str(payload.get('meeting_necessity') or 'UNKNOWN'),
            basis_refs=tuple(e['event_id'] for e in events if e['event_type'] not in ('DECISION_FRONTIER_COMPUTED', 'INFORMATION_ACTION_SELECTED', 'DECISION_FRONTIER_PRESENTED')))

    def record_decision_frontier(self, frontier) -> dict[str, Any]:
        """Append proposal evidence atomically against the current case revision."""
        from .decision_planning import MeetingDecisionFrontier, project_decision_frontier
        if not isinstance(frontier, MeetingDecisionFrontier):
            raise TypeError('PLANNER_TYPED_FRONTIER_REQUIRED')
        payload = frontier.to_dict()
        payload['decisionProjection'] = project_decision_frontier(frontier)
        with self._connect() as conn:
            hosted.begin_write(conn)
            case = conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?', 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                                (frontier.negotiation_id,)).fetchone()
            if case is None:
                raise KeyError(frontier.negotiation_id)
            if case['event_revision_id'] != frontier.event_revision_id:
                raise ValueError('PLANNER_REVISION_MISMATCH')
            return self._record_negotiation_event(conn,
                negotiation_id=frontier.negotiation_id,
                event_type='DECISION_FRONTIER_COMPUTED', actor_type='agent',
                actor_id='scheduling_agent', payload=payload)

    def latest_decision_frontier(self, negotiation_id: str) -> dict[str, Any] | None:
        """Current revision read model; historical replay reads pinned events directly."""
        with self._connect() as conn:
            case = conn.execute(hosted.sql_query('SELECT event_revision_id FROM meeting_time_negotiations WHERE negotiation_id=?', 'SELECT event_revision_id FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                                (negotiation_id,)).fetchone()
            if case is None:
                raise KeyError(negotiation_id)
            rows = conn.execute(hosted.sql_query("SELECT payload_json FROM meeting_time_negotiation_events WHERE negotiation_id=? AND event_type='DECISION_FRONTIER_COMPUTED' ORDER BY event_sequence DESC", "SELECT payload_json FROM meeting_time_negotiation_events WHERE negotiation_id=%s AND event_type='DECISION_FRONTIER_COMPUTED' ORDER BY event_sequence DESC"),
                                (negotiation_id,)).fetchall()
        for row in rows:
            payload = json.loads(row['payload_json'])
            if payload['event_revision_id'] == case['event_revision_id']:
                return payload
        return None

    def _negotiation_expiry(self, *, created_at: str, original_start_time: str) -> str:
        created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        try:
            original_start = datetime.fromisoformat(
                original_start_time.replace("Z", "+00:00")
            )
        except ValueError:
            original_start = created + timedelta(hours=48)
        candidate = min(
            original_start - timedelta(hours=1), created + timedelta(hours=48)
        )
        expires_at = max(candidate, created + timedelta(minutes=15))
        return expires_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    def _duration_minutes(self, payload: dict[str, Any]) -> int:
        try:
            start = datetime.fromisoformat(
                str(payload.get("start_time") or "").replace("Z", "+00:00")
            )
            end = datetime.fromisoformat(
                str(payload.get("end_time") or "").replace("Z", "+00:00")
            )
            return max(1, int((end - start).total_seconds() // 60))
        except ValueError:
            return int(payload.get("duration_minutes") or 30)

    def get_negotiation(self, negotiation_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(negotiation_id)
        return dict(row)

    def select_finalization_workflow_transition(
        self, negotiation_id: str, *, decision_source: str, actor_id: str
    ) -> bool:
        """Select the pinned controller after native consent/decision verification."""
        from contracts.workflow_execution import hash_value, verify_meeting_binding
        case = self.get_negotiation(negotiation_id)
        if not case.get("workflow_binding_json"):
            # Historical cases remain outside definition-driven qualification.
            return True
        binding = json.loads(case["workflow_binding_json"])
        verify_meeting_binding(binding, organization_id=case["organization_id"],
                               workspace_id=case["workspace_id"])
        if hash_value(binding) != case["workflow_binding_hash"]:
            raise ValueError("WORKFLOW_INSTANCE_BINDING_HASH_MISMATCH")
        terminal_controller = next((c for c in binding['execution']['controllers'] if c['edgeRef'] == 'finalize_to_terminal'), None)
        if not terminal_controller or terminal_controller['sourceRef'] != 'finalize_meeting' or terminal_controller['targetRef'] != 'terminal' or terminal_controller.get('conditionRef'):
            raise ValueError('WORKFLOW_TERMINAL_CONTROLLER_UNAVAILABLE')
        requester = decision_source == "requester_final_decision"
        source = "requester_decision" if requester else "evaluate_terminal_authority"
        edge_ref = "requester_to_finalize" if requester else "authority_to_finalize"
        controller = next((c for c in binding["execution"]["controllers"]
                           if c["edgeRef"] == edge_ref), None)
        if controller is None or controller["sourceRef"] != source or controller["targetRef"] != "finalize_meeting":
            raise ValueError("WORKFLOW_EXECUTION_CONTROLLER_UNAVAILABLE")
        operator = next((op for op in binding["execution"]["operators"]
                         if op["nodeRef"] == "finalize_meeting"), None)
        if operator is None or operator["operatorKind"] != "effect":
            raise ValueError("WORKFLOW_EXECUTION_BINDING_UNAVAILABLE")
        # These facts are native persisted state, never caller success/simulation flags.
        predicates = {
            "terminal_authority_consented": case["status"] == "consented",
            "terminal_authority_blocked": case["status"] not in {"consented", "requester_decided"},
            "requester_selected_slot": requester and case["status"] == "requester_decided",
        }
        condition = controller.get("conditionRef")
        if condition not in predicates:
            raise ValueError("WORKFLOW_EXECUTION_CONDITION_UNAVAILABLE")
        selected = predicates[condition]
        self.record_negotiation_event(
            negotiation_id=negotiation_id,
            event_type="WORKFLOW_TRANSITION_SELECTED" if selected else "WORKFLOW_TRANSITION_BLOCKED",
            actor_type="workflow_runtime", actor_id=actor_id,
            payload={"nodeRef": source, "controllerRef": edge_ref,
                     "targetRef": controller["targetRef"], "conditionRef": condition,
                     "conditionSatisfied": selected, "workflowHash": binding["workflowHash"],
                     "executionHash": binding["executionHash"],
                     "activationHash": binding["activationHash"],
                     "organizationId": case["organization_id"], "workspaceId": case["workspace_id"]},
        )
        return selected

    def set_negotiation_kanban_task(
        self,
        negotiation_id: str,
        *,
        kanban_task_id: str,
        actor_id: str = "meeting-rsvp-monitor",
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_negotiations
                SET kanban_task_id=COALESCE(kanban_task_id, ?), updated_at=?
                WHERE negotiation_id=?
                """, """
                UPDATE meeting_time_negotiations
                SET kanban_task_id=COALESCE(kanban_task_id, %s), updated_at=%s
                WHERE negotiation_id=%s
                """),
                (kanban_task_id, now, negotiation_id),
            )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            if row is None:
                raise KeyError(negotiation_id)
            if row["kanban_task_id"] != kanban_task_id:
                raise ValueError(
                    "negotiation already linked to a different Kanban task"
                )
            self._record_negotiation_event(
                conn,
                negotiation_id=negotiation_id,
                event_type="KANBAN_TASK_LINKED",
                actor_type="system",
                actor_id=actor_id,
                kanban_task_id=kanban_task_id,
                payload={"kanban_task_id": kanban_task_id},
        )
        return dict(row)

    def reserve_native_followup_effect(
        self,
        conn: sqlite3.Connection,
        *,
        negotiation_id: str,
        attendee_user_id: str,
        target_id: str,
        message: str,
        semantic_round: int,
    ) -> dict[str, Any]:
        message_event_id = _hash_id(
            "out",
            [
                "meeting_time_followup_effect:v1",
                negotiation_id,
                attendee_user_id,
                semantic_round,
            ],
            length=32,
        )
        now = utc_now_iso()
        payload = {
            "text": message,
            "target_id": target_id,
            "semantic_round": semantic_round,
        }
        try:
            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_time_negotiation_messages(
                    message_event_id, negotiation_id, direction,
                    participant_user_id, message_channel, message_id,
                    message_type, payload_json, agent_trace_ref, created_at
                ) VALUES (?, ?, 'outbound', ?, 'feishu', NULL,
                          'followup_reminder', ?, NULL, ?)
                """, """
                INSERT INTO meeting_time_negotiation_messages(
                    message_event_id, negotiation_id, direction,
                    participant_user_id, message_channel, message_id,
                    message_type, payload_json, agent_trace_ref, created_at
                ) VALUES (%s, %s, 'outbound', %s, 'feishu', NULL,
                          'followup_reminder', %s, NULL, %s)
                """),
                (
                    message_event_id,
                    negotiation_id,
                    attendee_user_id,
                    _json(payload),
                    now,
                ),
            )
            reserved = True
        except hosted.integrity_errors():
            reserved = False
        row = conn.execute(
            hosted.sql_query("""
            SELECT * FROM meeting_time_negotiation_messages
            WHERE message_event_id=?
            """, """
            SELECT * FROM meeting_time_negotiation_messages
            WHERE message_event_id=%s
            """),
            (message_event_id,),
        ).fetchone()
        if row is None:
            raise RuntimeError("followup outbound reservation missing")
        return {"reserved": reserved, "message": dict(row)}

    def get_native_followup_message(
        self,
        *,
        negotiation_id: str,
        attendee_user_id: str,
        semantic_round: int,
    ) -> dict[str, Any] | None:
        message_event_id = _hash_id(
            "out",
            [
                "meeting_time_followup_effect:v1",
                negotiation_id,
                attendee_user_id,
                semantic_round,
            ],
            length=32,
        )
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiation_messages
                WHERE message_event_id=?
                """, """
                SELECT * FROM meeting_time_negotiation_messages
                WHERE message_event_id=%s
                """),
                (message_event_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def complete_native_followup_effect(
        self,
        *,
        negotiation_id: str,
        attendee_user_id: str,
        message_event_id: str,
        provider_message_id: str,
        transaction_guard=None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            hosted.begin_write(conn)
            if transaction_guard is not None:
                transaction_guard(conn)
            row = conn.execute(
                hosted.sql_query("""
                SELECT message_id FROM meeting_time_negotiation_messages
                WHERE message_event_id=? AND negotiation_id=?
                  AND participant_user_id=? AND direction='outbound'
                """, """
                SELECT message_id FROM meeting_time_negotiation_messages
                WHERE message_event_id=%s AND negotiation_id=%s
                  AND participant_user_id=%s AND direction='outbound'
                """),
                (message_event_id, negotiation_id, attendee_user_id),
            ).fetchone()
            if row is None:
                raise KeyError(message_event_id)
            existing = str(row["message_id"] or "").strip()
            normalized = str(provider_message_id or "").strip()
            if not normalized:
                raise ValueError("provider_message_id is required")
            applied = False
            if not existing:
                conn.execute(
                    hosted.sql_query("""
                    UPDATE meeting_time_negotiation_messages
                    SET message_id=?
                    WHERE message_event_id=? AND message_id IS NULL
                    """, """
                    UPDATE meeting_time_negotiation_messages
                    SET message_id=%s
                    WHERE message_event_id=%s AND message_id IS NULL
                    """),
                    (normalized, message_event_id),
                )
                conn.execute(
                    hosted.sql_query("""
                    UPDATE meeting_time_negotiation_participants
                    SET followup_count=followup_count + 1,
                        last_followup_at=?, updated_at=?
                    WHERE negotiation_id=? AND attendee_user_id=?
                    """, """
                    UPDATE meeting_time_negotiation_participants
                    SET followup_count=followup_count + 1,
                        last_followup_at=%s, updated_at=%s
                    WHERE negotiation_id=%s AND attendee_user_id=%s
                    """),
                    (now, now, negotiation_id, attendee_user_id),
                )
                applied = True
            elif existing != normalized:
                raise ValueError("provider_message_id conflicts with completed followup")
            participant = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiation_participants
                WHERE negotiation_id=? AND attendee_user_id=?
                """, """
                SELECT * FROM meeting_time_negotiation_participants
                WHERE negotiation_id=%s AND attendee_user_id=%s
                """),
                (negotiation_id, attendee_user_id),
            ).fetchone()
            if participant is None:
                raise KeyError(f"{negotiation_id}:{attendee_user_id}")
        return {"applied": applied, "participant": dict(participant)}

    def negotiation_event_count(
        self, negotiation_id: str, *, conn: sqlite3.Connection | None = None
    ) -> int:
        if conn is not None:
            return int(
                conn.execute(
                    hosted.sql_query("SELECT COUNT(*) FROM meeting_time_negotiation_events WHERE negotiation_id=?", 'SELECT COUNT(*) FROM meeting_time_negotiation_events WHERE negotiation_id=%s'),
                    (negotiation_id,),
                ).fetchone()[0]
            )
        with self._connect() as owned:
            return self.negotiation_event_count(negotiation_id, conn=owned)

    def record_negotiation_followup_attempt(
        self,
        negotiation_id: str,
        *,
        attendee_user_id: str,
        status: str,
        error_detail: str | None = None,
    ) -> dict[str, Any]:
        if status not in {"sent", "failed"}:
            raise ValueError("invalid followup status")
        now = utc_now_iso()
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiation_participants WHERE negotiation_id=? AND attendee_user_id=?", 'SELECT * FROM meeting_time_negotiation_participants WHERE negotiation_id=%s AND attendee_user_id=%s'),
                (negotiation_id, attendee_user_id),
            ).fetchone()
            if row is None:
                raise KeyError(f"{negotiation_id}:{attendee_user_id}")
            if status == "sent":
                conn.execute(
                    hosted.sql_query("""
                    UPDATE meeting_time_negotiation_participants
                    SET followup_count=followup_count + 1,
                        last_followup_at=?,
                        updated_at=?
                    WHERE negotiation_id=? AND attendee_user_id=?
                    """, """
                    UPDATE meeting_time_negotiation_participants
                    SET followup_count=followup_count + 1,
                        last_followup_at=%s,
                        updated_at=%s
                    WHERE negotiation_id=%s AND attendee_user_id=%s
                    """),
                    (now, now, negotiation_id, attendee_user_id),
                )
            else:
                conn.execute(
                    hosted.sql_query("""
                    UPDATE meeting_time_negotiation_participants
                    SET updated_at=?
                    WHERE negotiation_id=? AND attendee_user_id=?
                    """, """
                    UPDATE meeting_time_negotiation_participants
                    SET updated_at=%s
                    WHERE negotiation_id=%s AND attendee_user_id=%s
                    """),
                    (now, negotiation_id, attendee_user_id),
                )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiation_participants WHERE negotiation_id=? AND attendee_user_id=?", 'SELECT * FROM meeting_time_negotiation_participants WHERE negotiation_id=%s AND attendee_user_id=%s'),
                (negotiation_id, attendee_user_id),
            ).fetchone()
        return dict(row)

    def set_negotiation_followup_cron_metadata(
        self,
        negotiation_id: str,
        *,
        followup_cron_job_id: str | None = _UNSET,
        followup_cron_status: str | None = _UNSET,
        followup_cron_last_tick_at: Any = _UNSET,
        followup_cron_failure_count: int | None = _UNSET,
        next_followup_at: str | None = _UNSET,
        expected_followup_cron_job_id: str | None = _UNSET,
        terminal_authority: str | None = _UNSET,
        terminal_at: str | None = _UNSET,
        terminal_reason: str | None = _UNSET,
        terminal_event_revision_id: str | None = _UNSET,
    ) -> dict[str, Any]:
        if (
            followup_cron_status is not _UNSET
            and followup_cron_status not in FOLLOWUP_CRON_STATUSES
        ):
            raise ValueError("invalid followup_cron_status")
        if (
            followup_cron_failure_count is not _UNSET
            and not isinstance(followup_cron_failure_count, int)
        ):
            raise ValueError("followup_cron_failure_count must be an integer")
        if (
            followup_cron_last_tick_at is not _UNSET
            and followup_cron_last_tick_at is not None
            and not isinstance(followup_cron_last_tick_at, str)
        ):
            raise ValueError("followup_cron_last_tick_at must be a string ISO8601 timestamp")
        if (
            next_followup_at is not _UNSET
            and next_followup_at is not None
            and not isinstance(next_followup_at, str)
        ):
            raise ValueError("next_followup_at must be a string ISO8601 timestamp")
        if (
            terminal_at is not _UNSET
            and terminal_at is not None
            and not isinstance(terminal_at, str)
        ):
            raise ValueError("terminal_at must be a string ISO8601 timestamp")
        if (
            terminal_authority is not _UNSET
            and terminal_authority is not None
            and not isinstance(terminal_authority, str)
        ):
            raise ValueError("terminal_authority must be a string")
        if (
            terminal_reason is not _UNSET
            and terminal_reason is not None
            and not isinstance(terminal_reason, str)
        ):
            raise ValueError("terminal_reason must be a string")
        if (
            terminal_event_revision_id is not _UNSET
            and terminal_event_revision_id is not None
            and not isinstance(terminal_event_revision_id, str)
        ):
            raise ValueError("terminal_event_revision_id must be a string")
        if (
            expected_followup_cron_job_id is not _UNSET
            and expected_followup_cron_job_id is not None
            and not isinstance(expected_followup_cron_job_id, str)
        ):
            raise ValueError("expected_followup_cron_job_id must be a string")

        assignments: list[str] = []
        values: list[Any] = []
        if followup_cron_job_id is not _UNSET:
            assignments.append(hosted.sql_query("followup_cron_job_id=?", 'followup_cron_job_id=%s'))
            values.append(followup_cron_job_id)
        if followup_cron_status is not _UNSET:
            assignments.append(hosted.sql_query("followup_cron_status=?", 'followup_cron_status=%s'))
            values.append(followup_cron_status)
        if followup_cron_last_tick_at is not _UNSET:
            assignments.append(hosted.sql_query("followup_cron_last_tick_at=?", 'followup_cron_last_tick_at=%s'))
            values.append(
                followup_cron_last_tick_at
                if followup_cron_last_tick_at is not None
                else None
            )
        if followup_cron_failure_count is not _UNSET:
            assignments.append(hosted.sql_query("followup_cron_failure_count=?", 'followup_cron_failure_count=%s'))
            values.append(followup_cron_failure_count)
        if next_followup_at is not _UNSET:
            assignments.append(hosted.sql_query("next_followup_at=?", 'next_followup_at=%s'))
            values.append(
                next_followup_at
                if next_followup_at is not None
                else None
            )
        if terminal_authority is not _UNSET:
            assignments.append(hosted.sql_query("terminal_authority=?", 'terminal_authority=%s'))
            values.append(terminal_authority)
        if terminal_at is not _UNSET:
            assignments.append(hosted.sql_query("terminal_at=?", 'terminal_at=%s'))
            values.append(terminal_at)
        if terminal_reason is not _UNSET:
            assignments.append(hosted.sql_query("terminal_reason=?", 'terminal_reason=%s'))
            values.append(terminal_reason)
        if terminal_event_revision_id is not _UNSET:
            assignments.append(hosted.sql_query("terminal_event_revision_id=?", 'terminal_event_revision_id=%s'))
            values.append(terminal_event_revision_id)
        if not assignments:
            raise ValueError("no followup cron fields provided")
        assignments.append(hosted.sql_query("updated_at=?", 'updated_at=%s'))
        values.append(utc_now_iso())
        values.append(negotiation_id)

        where_clause = hosted.sql_query("negotiation_id=?", 'negotiation_id=%s')
        if expected_followup_cron_job_id is not _UNSET:
            expected_followup_cron_job_id = str(expected_followup_cron_job_id or "").strip()
            if expected_followup_cron_job_id:
                where_clause = (
                    hosted.sql_query("negotiation_id=? AND followup_cron_job_id=?", 'negotiation_id=%s AND followup_cron_job_id=%s')
                )
                values.append(expected_followup_cron_job_id)
            else:
                where_clause = (
                    hosted.sql_query("negotiation_id=? AND (followup_cron_job_id IS NULL OR followup_cron_job_id='')", "negotiation_id=%s AND (followup_cron_job_id IS NULL OR followup_cron_job_id='')")
                )

        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            if row is None:
                raise KeyError(negotiation_id)
            set_clause = ", ".join(assignments)
            cursor = conn.execute(
                f"""
                UPDATE meeting_time_negotiations
                SET {set_clause}
                WHERE {where_clause}
                """,
                values,
            )
            if expected_followup_cron_job_id is not _UNSET and int(cursor.rowcount or 0) != 1:
                raise RuntimeError("followup cron ownership mismatch")
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            self._record_negotiation_event(
                conn,
                negotiation_id=negotiation_id,
                event_type="FOLLOWUP_CRON_METADATA_SET",
                actor_type="system",
                actor_id="meeting-rsvp-monitor",
                payload={"negotiation_id": negotiation_id},
            )
        return dict(row)

    def bump_followup_cron_failure(
        self,
        negotiation_id: str,
        *,
        terminal: bool = False,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            if row is None:
                raise KeyError(negotiation_id)
            failure_count = int(row["followup_cron_failure_count"] or 0) + 1
            status = "failed" if failure_count > 0 else "active"
            if terminal:
                status = "disabled"
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_negotiations
                SET followup_cron_failure_count=?, followup_cron_status=?, updated_at=?
                WHERE negotiation_id=?
                """, """
                UPDATE meeting_time_negotiations
                SET followup_cron_failure_count=%s, followup_cron_status=%s, updated_at=%s
                WHERE negotiation_id=%s
                """),
                (failure_count, status, now, negotiation_id),
            )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
        return dict(row)

    def ensure_followup_cron_ownership(
        self,
        negotiation_id: str,
        cron_name: str,
        *,
        owner_profile: str,
        owner_idempotency_key: str | None = None,
        workspace_id: str | None = None,
        cron_job_id: str | None = None,
        ttl_seconds: int = NEGOTIATION_CASE_LOCK_TTL_SECONDS * 2,
    ) -> bool:
        negotiation_id = str(negotiation_id or "").strip()
        cron_name = str(cron_name or "").strip()
        owner_profile = str(owner_profile or "").strip()
        owner_idempotency_key = str(owner_idempotency_key or "").strip()
        if not negotiation_id or not cron_name:
            raise ValueError("negotiation_id and cron_name are required")
        if not owner_profile:
            raise ValueError("owner_profile is required")
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        negotiation = self.get_negotiation(negotiation_id)
        if workspace_id is None:
            workspace_id = str(negotiation["workspace_id"])
        workspace_id = str(workspace_id or "").strip()
        if not workspace_id:
            raise ValueError("workspace_id is required")

        now = datetime.now(timezone.utc)
        now_iso = now.isoformat().replace("+00:00", "Z")
        lease_expires_at = (now + timedelta(seconds=ttl_seconds)).isoformat().replace(
            "+00:00", "Z"
        )

        for _ in range(2):
            with self._connect() as conn:
                row = conn.execute(
                    hosted.sql_query("""
                    SELECT * FROM meeting_time_negotiation_followup_crons
                    WHERE workspace_id=? AND negotiation_id=? AND cron_name=?
                    """, """
                    SELECT * FROM meeting_time_negotiation_followup_crons
                    WHERE workspace_id=%s AND negotiation_id=%s AND cron_name=%s
                    """),
                    (workspace_id, negotiation_id, cron_name),
                ).fetchone()
                if row is None:
                    try:
                        conn.execute(
                            hosted.sql_query("""
                            INSERT INTO meeting_time_negotiation_followup_crons(
                                owner_profile,
                                owner_idempotency_key,
                                workspace_id,
                                negotiation_id,
                                cron_name,
                                cron_job_id,
                                status,
                                acquired_at,
                                lease_expires_at,
                                updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """, """
                            INSERT INTO meeting_time_negotiation_followup_crons(
                                owner_profile,
                                owner_idempotency_key,
                                workspace_id,
                                negotiation_id,
                                cron_name,
                                cron_job_id,
                                status,
                                acquired_at,
                                lease_expires_at,
                                updated_at
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """),
                            (
                                owner_profile,
                                owner_idempotency_key,
                                workspace_id,
                                negotiation_id,
                                cron_name,
                                cron_job_id,
                                "active",
                                now_iso,
                                lease_expires_at,
                                now_iso,
                            ),
                        )
                        return True
                    except hosted.integrity_errors():
                        continue

                existing_owner = str(row["owner_profile"] or "")
                existing_key = str(row["owner_idempotency_key"] or "")
                existing_lease = _parse_utc_iso(str(row["lease_expires_at"] or ""))
                active = existing_lease is not None and existing_lease > now
                if active and (
                    existing_owner != owner_profile
                    or existing_key != owner_idempotency_key
                ):
                    raise RuntimeError("followup cron ownership conflict")

                conn.execute(
                    hosted.sql_query("""
                    UPDATE meeting_time_negotiation_followup_crons
                    SET owner_profile=?,
                        owner_idempotency_key=?,
                        status='active',
                        cron_job_id=COALESCE(?, cron_job_id),
                        acquired_at=?,
                        lease_expires_at=?,
                        updated_at=?
                    WHERE workspace_id=? AND negotiation_id=? AND cron_name=?
                    """, """
                    UPDATE meeting_time_negotiation_followup_crons
                    SET owner_profile=%s,
                        owner_idempotency_key=%s,
                        status='active',
                        cron_job_id=COALESCE(%s, cron_job_id),
                        acquired_at=%s,
                        lease_expires_at=%s,
                        updated_at=%s
                    WHERE workspace_id=%s AND negotiation_id=%s AND cron_name=%s
                    """),
                    (
                        owner_profile,
                        owner_idempotency_key,
                        cron_job_id,
                        now_iso,
                        lease_expires_at,
                        now_iso,
                        workspace_id,
                        negotiation_id,
                        cron_name,
                    ),
                )
                return True
        return False

    def has_followup_cron_ownership(self, negotiation_id: str) -> bool:
        with self._connect() as conn:
            return conn.execute(
                hosted.sql_query('SELECT 1 FROM meeting_time_negotiation_followup_crons WHERE negotiation_id=? LIMIT 1', 'SELECT 1 FROM meeting_time_negotiation_followup_crons WHERE negotiation_id=%s LIMIT 1'),
                (negotiation_id,),
            ).fetchone() is not None

    def release_followup_cron_ownership(
        self,
        negotiation_id: str,
        cron_name: str,
        *,
        owner_profile: str | None = None,
        owner_idempotency_key: str | None = None,
        workspace_id: str | None = None,
    ) -> bool:
        negotiation_id = str(negotiation_id or "").strip()
        cron_name = str(cron_name or "").strip()
        if not negotiation_id or not cron_name:
            raise ValueError("negotiation_id and cron_name are required")
        if workspace_id is None:
            negotiation = self.get_negotiation(negotiation_id)
            workspace_id = str(negotiation["workspace_id"])
        workspace_id = str(workspace_id or "").strip()
        if not workspace_id:
            raise ValueError("workspace_id is required")

        query = hosted.sql_query("""
            DELETE FROM meeting_time_negotiation_followup_crons
            WHERE workspace_id=? AND negotiation_id=? AND cron_name=?
        """, """
            DELETE FROM meeting_time_negotiation_followup_crons
            WHERE workspace_id=%s AND negotiation_id=%s AND cron_name=%s
        """)
        params: list[str] = [workspace_id, negotiation_id, cron_name]
        if owner_profile is not None:
            query += hosted.sql_query(" AND owner_profile=?", ' AND owner_profile=%s')
            params.append(owner_profile.strip())
        if owner_idempotency_key is not None:
            query += hosted.sql_query(" AND owner_idempotency_key=?", ' AND owner_idempotency_key=%s')
            params.append(owner_idempotency_key.strip())

        with self._connect() as conn:
            cursor = conn.execute(query, tuple(params))
            return bool(cursor.rowcount and cursor.rowcount > 0)

    def acquire_negotiation_case_lock(
        self,
        negotiation_id: str,
        *,
        owner: str,
        lease_ttl_seconds: int = NEGOTIATION_CASE_LOCK_TTL_SECONDS,
    ) -> bool:
        if not owner.strip():
            raise ValueError("owner is required")
        if lease_ttl_seconds <= 0:
            raise ValueError("lease_ttl_seconds must be positive")
        owner = owner.strip()
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat().replace("+00:00", "Z")
        expires_at = (now + timedelta(seconds=lease_ttl_seconds)).isoformat().replace(
            "+00:00", "Z"
        )
        with self._connect() as conn:
            # Ensure negotiation exists before writing a lock row.
            existing = conn.execute(
                hosted.sql_query("SELECT 1 FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT 1 FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            if existing is None:
                raise KeyError(negotiation_id)
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiation_case_locks WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiation_case_locks WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            if row is None:
                conn.execute(
                    hosted.sql_query("""
                    INSERT INTO meeting_time_negotiation_case_locks(
                        negotiation_id, owner, lease_expires_at, acquired_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """, """
                    INSERT INTO meeting_time_negotiation_case_locks(
                        negotiation_id, owner, lease_expires_at, acquired_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s)
                    """),
                    (negotiation_id, owner, expires_at, now_iso, now_iso),
                )
                return True
            prior_owner = str(row["owner"] or "")
            prior_expiry = _parse_utc_iso(str(row["lease_expires_at"] or ""))
            if prior_expiry is None or prior_expiry <= now or prior_owner == owner:
                conn.execute(
                    hosted.sql_query("""
                    UPDATE meeting_time_negotiation_case_locks
                    SET owner=?,
                        lease_expires_at=?,
                        acquired_at=?,
                        updated_at=?
                    WHERE negotiation_id=?
                    """, """
                    UPDATE meeting_time_negotiation_case_locks
                    SET owner=%s,
                        lease_expires_at=%s,
                        acquired_at=%s,
                        updated_at=%s
                    WHERE negotiation_id=%s
                    """),
                    (owner, expires_at, now_iso, now_iso, negotiation_id),
                )
                return True
            return False

    def release_negotiation_case_lock(self, negotiation_id: str, *, owner: str) -> bool:
        if not owner.strip():
            return False
        owner = owner.strip()
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("DELETE FROM meeting_time_negotiation_case_locks "
                "WHERE negotiation_id=? AND owner=?", 'DELETE FROM meeting_time_negotiation_case_locks WHERE negotiation_id=%s AND owner=%s'),
                (negotiation_id, owner),
            )
        return bool(row.rowcount and row.rowcount > 0)

    def list_negotiations_for_monitor(self, monitor_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiations
                WHERE monitor_id=?
                ORDER BY created_at, negotiation_id
                """, """
                SELECT * FROM meeting_time_negotiations
                WHERE monitor_id=%s
                ORDER BY created_at, negotiation_id
                """),
                (monitor_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_negotiation_kanban_task_cleaned(
        self,
        negotiation_id: str,
        *,
        kanban_task_id: str,
        reason: str,
        actor_id: str = "meeting-rsvp-monitor",
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            if row is None:
                raise KeyError(negotiation_id)
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_negotiations
                SET kanban_task_id=NULL, updated_at=?
                WHERE negotiation_id=? AND kanban_task_id=?
                """, """
                UPDATE meeting_time_negotiations
                SET kanban_task_id=NULL, updated_at=%s
                WHERE negotiation_id=%s AND kanban_task_id=%s
                """),
                (now, negotiation_id, kanban_task_id),
            )
            self._record_negotiation_event(
                conn,
                negotiation_id=negotiation_id,
                event_type="KANBAN_TASK_CLEANED",
                actor_type="system",
                actor_id=actor_id,
                kanban_task_id=kanban_task_id,
                payload={"kanban_task_id": kanban_task_id, "reason": reason},
            )
            refreshed = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
        return dict(refreshed)

    def set_message_kanban_comment(
        self,
        message_event_id: str,
        *,
        kanban_comment_id: str,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_negotiation_messages
                SET kanban_comment_id=COALESCE(kanban_comment_id, ?)
                WHERE message_event_id=?
                """, """
                UPDATE meeting_time_negotiation_messages
                SET kanban_comment_id=COALESCE(kanban_comment_id, %s)
                WHERE message_event_id=%s
                """),
                (kanban_comment_id, message_event_id),
            )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiation_messages WHERE message_event_id=?", 'SELECT * FROM meeting_time_negotiation_messages WHERE message_event_id=%s'),
                (message_event_id,),
            ).fetchone()
            if row is None:
                raise KeyError(message_event_id)
            if row["kanban_comment_id"] != kanban_comment_id:
                raise ValueError("message already linked to a different Kanban comment")
            negotiation = conn.execute(
                hosted.sql_query("SELECT kanban_task_id FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT kanban_task_id FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (row["negotiation_id"],),
            ).fetchone()
            self._record_negotiation_event(
                conn,
                negotiation_id=row["negotiation_id"],
                event_type="KANBAN_COMMENT_LINKED",
                actor_type="system",
                actor_id="meeting-time-negotiator",
                kanban_task_id=negotiation["kanban_task_id"] if negotiation else None,
                payload={
                    "message_event_id": message_event_id,
                    "kanban_comment_id": kanban_comment_id,
                },
            )
        return dict(row)

    def list_negotiation_participants(
        self, negotiation_id: str
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiation_participants
                WHERE negotiation_id=?
                ORDER BY role DESC, attendee_user_id
                """, """
                SELECT * FROM meeting_time_negotiation_participants
                WHERE negotiation_id=%s
                ORDER BY role DESC, attendee_user_id
                """),
                (negotiation_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_negotiation_events(self, negotiation_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiation_events
                WHERE negotiation_id=?
                ORDER BY event_sequence
                """, """
                SELECT * FROM meeting_time_negotiation_events
                WHERE negotiation_id=%s
                ORDER BY event_sequence
                """),
                (negotiation_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def consume_semantic_basis(self, *, ctx, projection_store, checkpoint_service,
                               build_store, authority_resolver, basis_pin,
                               comparison, read_mode):
        """Native read and immutable input event share the owner write fence."""
        from pathlib import Path
        from services.decision_trajectory_projection_service import DecisionTrajectoryProjectionService
        if not ctx or not ctx.authenticated:
            raise ValueError('CONTINUATION_AUTHENTICATED_CONTEXT_REQUIRED')
        if not Path(self.path).resolve().is_relative_to(Path(ctx.workspace_root).resolve()):
            raise ValueError('CONTINUATION_PATH_OUTSIDE_WORKSPACE')
        # The pending case is resolved from the exact basis, not caller labels.
        from contracts.decision_trajectory_projection import SemanticContinuationBasisV1
        basis = projection_store.get_derived_projection(basis_pin.artifact_ref,
            organization_id=ctx.organization_id, workspace_id=ctx.workspace_id,
            contract_type=SemanticContinuationBasisV1)
        if len(basis.pending_owner_refs) != 1:
            raise ValueError('CONTINUATION_CASE_MISMATCH')
        case_id = basis.pending_owner_refs[0]
        with self._connect() as conn:
            hosted.begin_write(conn)
            case = conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?', 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'), (case_id,)).fetchone()
            if case is None:
                raise KeyError(case_id)
            events = [dict(row) for row in conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiation_events WHERE negotiation_id=? ORDER BY event_sequence', 'SELECT * FROM meeting_time_negotiation_events WHERE negotiation_id=%s ORDER BY event_sequence'), (case_id,))]
            if any(row['event_type'] == 'SEMANTIC_BASIS_CONSUMED' for row in events):
                raise ValueError('CONTINUATION_ALREADY_CONSUMED')
            native_state = {'case':dict(case), 'events':events, 'slots':self.list_candidate_slots(case_id)}
            command, consumed = DecisionTrajectoryProjectionService.resolve_meeting_continuation(
                ctx=ctx, projection_store=projection_store, checkpoint_service=checkpoint_service,
                build_store=build_store, authority_resolver=authority_resolver, basis_pin=basis_pin,
                comparison=comparison, read_mode=read_mode, native_state=native_state)
            self._record_negotiation_event(conn, negotiation_id=case_id,
                event_type='SEMANTIC_BASIS_CONSUMED', actor_type='runtime',
                actor_id='meeting-coordinator-runtime', payload={'consumption':consumed})
        return command, consumed

    def read_workflow_execution(self, negotiation_id: str) -> dict[str, Any]:
        """Read the pinned native projection; retrieval never emits a receipt."""
        from contracts.workflow_execution import replay_meeting_execution, hash_value
        with self._connect() as conn:
            conn.execute('BEGIN')
            case = conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?', 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),(negotiation_id,)).fetchone()
            if not case:
                raise KeyError(negotiation_id)
            if not case['workflow_binding_json']:
                raise ValueError('WORKFLOW_LEGACY_INSTANCE_UNBOUND')
            binding = json.loads(case['workflow_binding_json'])
            if binding['organizationId'] != case['organization_id'] or binding['workspaceId'] != case['workspace_id'] or hash_value(binding) != case['workflow_binding_hash']:
                raise ValueError('WORKFLOW_INSTANCE_BINDING_HASH_MISMATCH')
            events = [dict(row) for row in conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiation_events WHERE negotiation_id=? ORDER BY event_sequence', 'SELECT * FROM meeting_time_negotiation_events WHERE negotiation_id=%s ORDER BY event_sequence'),(negotiation_id,))]
            projection = replay_meeting_execution(binding=binding,instance_id=negotiation_id,events=events)
            sealed = conn.execute(hosted.sql_query('SELECT evidence_json FROM meeting_workflow_execution_receipts WHERE negotiation_id=? AND event_count=?', 'SELECT evidence_json FROM meeting_workflow_execution_receipts WHERE negotiation_id=%s AND event_count=%s'),(negotiation_id,len(events))).fetchone()
            receipt = json.loads(sealed['evidence_json'])['receipt'] if sealed else None
            if receipt:
                replay_meeting_execution(binding=binding,instance_id=negotiation_id,events=events,receipt=receipt)
        return {'binding':binding, **projection, 'receipt':receipt}

    def seal_workflow_execution(self, negotiation_id: str) -> dict[str, Any]:
        """Seal a native owner snapshot; no caller-supplied claims or artifacts."""
        from contracts.workflow_execution import replay_meeting_execution, meeting_execution_receipt, hash_value
        with self._connect() as conn:
            hosted.begin_write(conn)
            case = conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?', 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),(negotiation_id,)).fetchone()
            if not case:
                raise KeyError(negotiation_id)
            if not case['workflow_binding_json']:
                raise ValueError('WORKFLOW_LEGACY_INSTANCE_UNBOUND')
            binding = json.loads(case['workflow_binding_json'])
            if binding['organizationId'] != case['organization_id'] or binding['workspaceId'] != case['workspace_id'] or hash_value(binding) != case['workflow_binding_hash']:
                raise ValueError('WORKFLOW_INSTANCE_BINDING_HASH_MISMATCH')
            events = [dict(row) for row in conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiation_events WHERE negotiation_id=? ORDER BY event_sequence', 'SELECT * FROM meeting_time_negotiation_events WHERE negotiation_id=%s ORDER BY event_sequence'),(negotiation_id,))]
            projection = replay_meeting_execution(binding=binding,instance_id=negotiation_id,events=events)
            receipt = meeting_execution_receipt(binding=binding,instance_id=negotiation_id,events=events,projection=projection)
            evidence = {'binding':binding, 'events':events, **projection, 'receipt':receipt}
            prior = conn.execute(hosted.sql_query('SELECT evidence_json FROM meeting_workflow_execution_receipts WHERE negotiation_id=? AND event_count=?', 'SELECT evidence_json FROM meeting_workflow_execution_receipts WHERE negotiation_id=%s AND event_count=%s'),(negotiation_id,len(events))).fetchone()
            if prior:
                if json.loads(prior['evidence_json']) != evidence:
                    raise ValueError('WORKFLOW_RECEIPT_IMMUTABILITY_VIOLATION')
            else:
                conn.execute(hosted.sql_query('INSERT INTO meeting_workflow_execution_receipts VALUES (?,?,?,?)', 'INSERT INTO meeting_workflow_execution_receipts VALUES (%s,%s,%s,%s)'),(receipt['receipt_hash'],negotiation_id,len(events),_json(evidence)))
        return evidence

    def list_negotiation_messages(self, negotiation_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiation_messages
                WHERE negotiation_id=?
                ORDER BY created_at, message_event_id
                """, """
                SELECT * FROM meeting_time_negotiation_messages
                WHERE negotiation_id=%s
                ORDER BY created_at, message_event_id
                """),
                (negotiation_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_negotiation_votes(self, negotiation_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiation_votes
                WHERE negotiation_id=?
                ORDER BY created_at, vote_id
                """, """
                SELECT * FROM meeting_time_negotiation_votes
                WHERE negotiation_id=%s
                ORDER BY created_at, vote_id
                """),
                (negotiation_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_finalize_attempts(self, negotiation_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_finalize_attempts
                WHERE negotiation_id=?
                ORDER BY created_at, finalize_attempt_id
                """, """
                SELECT * FROM meeting_time_finalize_attempts
                WHERE negotiation_id=%s
                ORDER BY created_at, finalize_attempt_id
                """),
                (negotiation_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def set_negotiation_participant_rsvp_status(
        self,
        *,
        negotiation_id: str,
        attendee_user_id: str,
        response_status: str,
        responded: bool = True,
    ) -> dict[str, Any]:
        normalized = str(response_status or "").strip().lower()
        if normalized not in {
            "unknown",
            "asked",
            "accepted_slot",
            "declined_slot",
            "proposed_slot",
            "abstained",
        }:
            raise ValueError("invalid negotiation response status")
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_negotiation_participants
                SET latest_response_status=?,
                    last_response_at=COALESCE(?, last_response_at),
                    responded_at=COALESCE(?, last_response_at),
                    updated_at=?
                WHERE negotiation_id=? AND attendee_user_id=?
                """, """
                UPDATE meeting_time_negotiation_participants
                SET latest_response_status=%s,
                    last_response_at=COALESCE(%s, last_response_at),
                    responded_at=COALESCE(%s, last_response_at),
                    updated_at=%s
                WHERE negotiation_id=%s AND attendee_user_id=%s
                """),
                (normalized, now if responded else None, now if responded else None, now, negotiation_id, attendee_user_id),
            )
            row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiation_participants
                WHERE negotiation_id=? AND attendee_user_id=?
                """, """
                SELECT * FROM meeting_time_negotiation_participants
                WHERE negotiation_id=%s AND attendee_user_id=%s
                """),
                (negotiation_id, attendee_user_id),
            ).fetchone()
        if row is None:
            raise KeyError(f"{negotiation_id}:{attendee_user_id}")
        return dict(row)

    def list_new_declined_attendees_requiring_negotiation(
        self,
        monitor_id: str,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=?
                  AND response_status='declined'
                  AND negotiation_status='none'
                ORDER BY attendee_user_id
                """, """
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=%s
                  AND response_status='declined'
                  AND negotiation_status='none'
                ORDER BY attendee_user_id
                """),
                (monitor_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_api_continuation_result(self, negotiation_id, continuation_id):
        for event in self.list_negotiation_events(negotiation_id):
            if event['event_type']=='API_CONTINUATION_RESULT':
                if hashlib.sha256(event['payload_json'].encode()).hexdigest()!=event['payload_hash']:raise ValueError('API_RESULT_HASH_MISMATCH')
                payload=json.loads(event['payload_json'])
                if payload.get('continuation_id')==continuation_id:
                    return payload
        return None

    def commit_api_continuation_result(self, record, *, response, runtime_context, connection=None):
        """G1 version fencing and result history commit in the existing domain transaction."""
        from contracts.workflow_execution import authorize_meeting_requester_mutation,hash_value,verify_meeting_binding
        from agents.durable_event_arbitration import DurableEventInbox,WorkflowVersion
        authorize_meeting_requester_mutation(self.get_negotiation(record.workflow_id),runtime_context.user_id,runtime_context)
        payload=json.loads(record.payload_json)
        if len(response.encode('utf-8'))>16384: raise ValueError('API_RESULT_TOO_LARGE')
        def state(conn):
            row=conn.execute(hosted.sql_query('SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?', 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),(record.workflow_id,)).fetchone()
            if row is None: raise KeyError(record.workflow_id)
            case=dict(row)
            authorize_meeting_requester_mutation(case,runtime_context.user_id,runtime_context)
            verify_meeting_binding(json.loads(case['workflow_binding_json']),organization_id=case['organization_id'],workspace_id=case['workspace_id'])
            if hash_value(json.loads(case['actor_origin_json'] or 'null'))!=payload['api_actor_origin_hash']:
                raise ValueError('API_ORIGIN_HASH_MISMATCH')
            return WorkflowVersion(self.negotiation_event_count(record.workflow_id,conn=conn),case['status'] in TERMINAL_NEGOTIATION_STATUSES)
        def transition(conn,current):
            if current.terminal: return current,None
            result={'continuation_id':record.continuation_id,'origin_hash':payload['api_actor_origin_hash'],
                'input_hash':record.payload_hash,'response':response,'response_hash':hash_value(response),
                'workflow_id':record.workflow_id,'event_id':record.event_id,
                'workflow_binding_hash':hash_value(json.loads(conn.execute(hosted.sql_query('SELECT workflow_binding_json FROM meeting_time_negotiations WHERE negotiation_id=?', 'SELECT workflow_binding_json FROM meeting_time_negotiations WHERE negotiation_id=%s'),(record.workflow_id,)).fetchone()[0])),
                'resulting_version':current.version+1}
            self._record_negotiation_event(conn,negotiation_id=record.workflow_id,event_type='API_CONTINUATION_RESULT',
                actor_type='system',actor_id='semantier_embedded_api',payload=result,
                prior_state_version=current.version,next_state_version=current.version+1)
            return WorkflowVersion(current.version+1,False),result
        accepted=DurableEventInbox(self.path).accept(workflow_type='meeting_negotiation',workflow_id=record.workflow_id,
            event_id='api-result:'+record.continuation_id,event_type='API_CONTINUATION_RESULT',dedupe_key='api-result:'+record.continuation_id,
            expected_state_version=payload['expected_domain_version'],load_state=state,transition=transition,connection=connection)
        # Never report a stale/terminal no-op as an advancement.
        return accepted.value or self.get_api_continuation_result(record.workflow_id,record.continuation_id)

    def create_or_get_negotiation_case(
        self,
        *,
        monitor_id: str,
        event_revision_id: str,
        trigger_attendee_user_id: str,
        session_id: str | None = None,
        workflow_binding: dict[str, Any] | None = None,
        runtime_context=None,
        actor_origin=None,
        admission_request_hash: str | None = None,
    ) -> dict[str, Any]:
        from contracts.workflow_execution import verify_meeting_binding, hash_value
        if runtime_context is not None:
            if not runtime_context.authenticated:
                raise ValueError('authentication required')
            if workflow_binding is None:
                raise ValueError('WORKFLOW_BINDING_REQUIRED')
        if workflow_binding is not None:
            if runtime_context is None:
                raise ValueError('WORKFLOW_AUTHENTICATED_CONTEXT_REQUIRED')
            verify_meeting_binding(workflow_binding, organization_id=runtime_context.organization_id, workspace_id=runtime_context.workspace_id)
        if actor_origin is not None:
            from agents.meeting_api_origin import verify_prospective_origin
            verify_prospective_origin(actor_origin,runtime_context,workflow_binding)
        now = utc_now_iso()
        with self._connect() as conn:
            hosted.begin_write(conn)
            monitor_row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_rsvp_monitors WHERE monitor_id=?", 'SELECT * FROM meeting_rsvp_monitors WHERE monitor_id=%s FOR UPDATE'),
                (monitor_id,),
            ).fetchone()
            if monitor_row is None:
                raise KeyError(monitor_id)
            monitor = dict(monitor_row)
            if hosted.is_postgres(conn):
                marker = conn.execute('SELECT request_hash FROM meeting_core_admissions WHERE monitor_id=%s AND event_revision_id=%s', (monitor_id, event_revision_id)).fetchone()
                if marker is not None and marker['request_hash'] != admission_request_hash:
                    raise PermissionError('meeting admission reserved for another request')
                if marker is None and admission_request_hash is not None:
                    raise PermissionError('meeting admission reservation missing')
            if runtime_context is not None and monitor['workspace_id'] != runtime_context.workspace_id:
                raise ValueError('WORKFLOW_SCOPE_MISMATCH')
            payload = json.loads(str(monitor.get("payload_json") or "{}"))
            resolved_session_id = str(
                session_id or payload.get("session_id") or ""
            ).strip()
            negotiation_id = _negotiation_id(
                monitor["workspace_id"],
                monitor["event_id"],
                event_revision_id,
            )
            existing_row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiations
                WHERE monitor_id=? AND event_revision_id=?
                """, """
                SELECT * FROM meeting_time_negotiations
                WHERE monitor_id=%s AND event_revision_id=%s
                """),
                (monitor_id, event_revision_id),
            ).fetchone()
            if existing_row is None:
                start_time = str(
                    payload.get("start_time")
                    or payload.get("meeting_start_time")
                    or now
                )
                end_time = str(
                    payload.get("end_time")
                    or payload.get("meeting_end_time")
                    or start_time
                )
                trigger_ids = [trigger_attendee_user_id]
                conn.execute(
                    hosted.sql_query("""
                    INSERT INTO meeting_time_negotiations(
                        negotiation_id, monitor_id, workspace_id, event_id,
                        event_revision_id, calendar_id, creator_user_id,
                        session_id,
                        declined_attendee_user_id, status, current_round, max_rounds,
                        duration_minutes, timezone, original_start_time,
                        original_end_time, selected_slot_json,
                        creator_delivery_binding_json, payload_json,
                        last_agent_error, failure_reason, created_at, updated_at,
                        completed_at, kanban_task_id, expires_at_utc, finalize_status,
                        finalize_attempt_id, trigger_attendee_user_ids_json,
                        organization_id, workflow_binding_json, workflow_binding_hash, actor_origin_json
                    )
                    VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_decliner_input',
                        0, 5, ?, ?, ?, ?, NULL, ?, ?, NULL, NULL,
                        ?, ?, NULL, NULL, ?, 'not_started', NULL, ?, ?, ?, ?, ?
                    )
                    """, """
                    INSERT INTO meeting_time_negotiations(
                        negotiation_id, monitor_id, workspace_id, event_id,
                        event_revision_id, calendar_id, creator_user_id,
                        session_id,
                        declined_attendee_user_id, status, current_round, max_rounds,
                        duration_minutes, timezone, original_start_time,
                        original_end_time, selected_slot_json,
                        creator_delivery_binding_json, payload_json,
                        last_agent_error, failure_reason, created_at, updated_at,
                        completed_at, kanban_task_id, expires_at_utc, finalize_status,
                        finalize_attempt_id, trigger_attendee_user_ids_json,
                        organization_id, workflow_binding_json, workflow_binding_hash, actor_origin_json
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending_decliner_input',
                        0, 5, %s, %s, %s, %s, NULL, %s, %s, NULL, NULL,
                        %s, %s, NULL, NULL, %s, 'not_started', NULL, %s, %s, %s, %s, %s
                    )
                    """),
                    (
                        negotiation_id,
                        monitor_id,
                        monitor["workspace_id"],
                        monitor["event_id"],
                        event_revision_id,
                        monitor["calendar_id"],
                        monitor["creator_user_id"],
                        resolved_session_id,
                        trigger_attendee_user_id,
                        self._duration_minutes(payload),
                        str(payload.get("timezone") or "UTC"),
                        start_time,
                        end_time,
                        monitor["creator_delivery_binding_json"],
                        _json(payload),
                        now,
                        now,
                        self._negotiation_expiry(
                            created_at=now, original_start_time=start_time
                        ),
                        _json(trigger_ids),
                        runtime_context.organization_id if workflow_binding else None,
                        _json(workflow_binding) if workflow_binding else None,
                        hash_value(workflow_binding) if workflow_binding else None,
                        _json(actor_origin) if actor_origin else None,
                    ),
                )
                self._record_negotiation_event(
                    conn,
                    negotiation_id=negotiation_id,
                    event_type="CASE_CREATED",
                    actor_type="cron",
                    actor_id="meeting-rsvp-monitor",
                    next_state="pending_decliner_input",
                    payload={
                        "monitor_id": monitor_id,
                        "event_revision_id": event_revision_id,
                        "trigger_attendee_user_id": trigger_attendee_user_id,
                        "actor_origin": actor_origin,
                    },
                )
            else:
                negotiation_id = existing_row["negotiation_id"]
                if actor_origin is not None:
                    old_origin=json.loads(existing_row['actor_origin_json'] or 'null')
                    # Capture time is provenance, not retry identity. Never backfill.
                    if old_origin is None or {k:v for k,v in old_origin.items() if k!='captured_at'} != {k:v for k,v in actor_origin.items() if k!='captured_at'}:
                        raise ValueError('ACTOR_ORIGIN_REBINDING_FORBIDDEN')
                if workflow_binding is not None and (existing_row['workflow_binding_hash'] != hash_value(workflow_binding) or json.loads(existing_row['workflow_binding_json'] or 'null') != workflow_binding):
                    raise ValueError('WORKFLOW_INSTANCE_REBINDING_FORBIDDEN')
                if runtime_context is not None and (existing_row['organization_id'] != runtime_context.organization_id or existing_row['workspace_id'] != runtime_context.workspace_id):
                    raise ValueError('WORKFLOW_SCOPE_MISMATCH')
                if resolved_session_id and not existing_row["session_id"]:
                    conn.execute(
                        hosted.sql_query("""
                        UPDATE meeting_time_negotiations
                        SET session_id=?
                        WHERE negotiation_id=?
                        """, """
                        UPDATE meeting_time_negotiations
                        SET session_id=%s
                        WHERE negotiation_id=%s
                        """),
                        (resolved_session_id, negotiation_id),
                    )

            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            negotiation = dict(row)
            attendee_row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=? AND attendee_user_id=?
                """, """
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=%s AND attendee_user_id=%s
                """),
                (monitor_id, trigger_attendee_user_id),
            ).fetchone()
            if attendee_row is None:
                raise KeyError(f"{monitor_id}:{trigger_attendee_user_id}")
            attendee = dict(attendee_row)

            if negotiation["status"] in TERMINAL_NEGOTIATION_STATUSES:
                self._record_negotiation_event(
                    conn,
                    negotiation_id=negotiation_id,
                    event_type="LATE_DECLINE_AFTER_TERMINAL_CASE",
                    actor_type="cron",
                    actor_id="meeting-rsvp-monitor",
                    prior_state=negotiation["status"],
                    payload={
                        "trigger_attendee_user_id": trigger_attendee_user_id,
                        "monitor_id": monitor_id,
                    },
                )
                return negotiation

            trigger_ids = json.loads(
                str(negotiation["trigger_attendee_user_ids_json"] or "[]")
            )
            if trigger_attendee_user_id not in trigger_ids:
                trigger_ids.append(trigger_attendee_user_id)
                trigger_ids = sorted(trigger_ids)
                conn.execute(
                    hosted.sql_query("""
                    UPDATE meeting_time_negotiations
                    SET trigger_attendee_user_ids_json=?, updated_at=?
                    WHERE negotiation_id=?
                    """, """
                    UPDATE meeting_time_negotiations
                    SET trigger_attendee_user_ids_json=%s, updated_at=%s
                    WHERE negotiation_id=%s
                    """),
                    (_json(trigger_ids), now, negotiation_id),
                )
                self._record_negotiation_event(
                    conn,
                    negotiation_id=negotiation_id,
                    event_type="DECLINE_ADDED_TO_EXISTING_CASE",
                    actor_type="cron",
                    actor_id="meeting-rsvp-monitor",
                    prior_state=negotiation["status"],
                    next_state=negotiation["status"],
                    payload={"trigger_attendee_user_id": trigger_attendee_user_id},
                )

            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_time_negotiation_participants(
                    negotiation_id, attendee_user_id, message_user_id, display_name,
                    role, required_for_consent, latest_response_status,
                    latest_slot_id, last_contacted_at, last_response_at,
                    delivery_status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, 'decliner', 1, 'unknown', NULL, NULL, NULL, 'ready', ?, ?)
                ON CONFLICT(negotiation_id, attendee_user_id) DO UPDATE SET
                    role='decliner',
                    required_for_consent=1,
                    message_user_id=excluded.message_user_id,
                    display_name=excluded.display_name,
                    updated_at=excluded.updated_at
                """, """
                INSERT INTO meeting_time_negotiation_participants(
                    negotiation_id, attendee_user_id, message_user_id, display_name,
                    role, required_for_consent, latest_response_status,
                    latest_slot_id, last_contacted_at, last_response_at,
                    delivery_status, created_at, updated_at
                )
                VALUES (%s, %s, %s, %s, 'decliner', 1, 'unknown', NULL, NULL, NULL, 'ready', %s, %s)
                ON CONFLICT(negotiation_id, attendee_user_id) DO UPDATE SET
                    role='decliner',
                    required_for_consent=1,
                    message_user_id=excluded.message_user_id,
                    display_name=excluded.display_name,
                    updated_at=excluded.updated_at
                """),
                (
                    negotiation_id,
                    trigger_attendee_user_id,
                    attendee.get("message_user_id"),
                    attendee.get("display_name"),
                    now,
                    now,
                ),
            )
            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_time_negotiation_participants(
                    negotiation_id, attendee_user_id, message_user_id, display_name,
                    role, required_for_consent, latest_response_status,
                    latest_slot_id, last_contacted_at, last_response_at,
                    delivery_status, created_at, updated_at
                )
                VALUES (?, ?, NULL, NULL, 'requester', 0, 'unknown', NULL, NULL, NULL, 'ready', ?, ?)
                ON CONFLICT(negotiation_id, attendee_user_id) DO UPDATE SET updated_at=excluded.updated_at
                """, """
                INSERT INTO meeting_time_negotiation_participants(
                    negotiation_id, attendee_user_id, message_user_id, display_name,
                    role, required_for_consent, latest_response_status,
                    latest_slot_id, last_contacted_at, last_response_at,
                    delivery_status, created_at, updated_at
                )
                VALUES (%s, %s, NULL, NULL, 'requester', 0, 'unknown', NULL, NULL, NULL, 'ready', %s, %s)
                ON CONFLICT(negotiation_id, attendee_user_id) DO UPDATE SET updated_at=excluded.updated_at
                """),
                (negotiation_id, monitor["creator_user_id"], now, now),
            )
            attendee_rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=?
                ORDER BY attendee_user_id
                """, """
                SELECT * FROM meeting_rsvp_attendees
                WHERE monitor_id=%s
                ORDER BY attendee_user_id
                """),
                (monitor_id,),
            ).fetchall()
            for participant_row in attendee_rows:
                participant = dict(participant_row)
                participant_user_id = str(participant["attendee_user_id"])
                if participant_user_id == trigger_attendee_user_id:
                    continue
                conn.execute(
                    hosted.sql_query("""
                    INSERT INTO meeting_time_negotiation_participants(
                        negotiation_id, attendee_user_id, message_user_id, display_name,
                        role, required_for_consent, latest_response_status,
                        latest_slot_id, last_contacted_at, last_response_at,
                        delivery_status, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, 'attendee', 1, 'unknown', NULL, NULL, NULL, 'ready', ?, ?)
                    ON CONFLICT(negotiation_id, attendee_user_id) DO UPDATE SET
                        message_user_id=excluded.message_user_id,
                        display_name=excluded.display_name,
                        updated_at=excluded.updated_at
                    """, """
                    INSERT INTO meeting_time_negotiation_participants(
                        negotiation_id, attendee_user_id, message_user_id, display_name,
                        role, required_for_consent, latest_response_status,
                        latest_slot_id, last_contacted_at, last_response_at,
                        delivery_status, created_at, updated_at
                    )
                    VALUES (%s, %s, %s, %s, 'attendee', 1, 'unknown', NULL, NULL, NULL, 'ready', %s, %s)
                    ON CONFLICT(negotiation_id, attendee_user_id) DO UPDATE SET
                        message_user_id=excluded.message_user_id,
                        display_name=excluded.display_name,
                        updated_at=excluded.updated_at
                    """),
                    (
                        negotiation_id,
                        participant_user_id,
                        participant.get("message_user_id"),
                        participant.get("display_name"),
                        now,
                        now,
                    ),
                )
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_rsvp_attendees
                SET negotiation_status='created', negotiation_id=?
                WHERE monitor_id=? AND attendee_user_id=?
                """, """
                UPDATE meeting_rsvp_attendees
                SET negotiation_status='created', negotiation_id=%s
                WHERE monitor_id=%s AND attendee_user_id=%s
                """),
                (negotiation_id, monitor_id, trigger_attendee_user_id),
            )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
        return dict(row)

    def transition_negotiation_state(
        self,
        negotiation_id: str,
        *,
        expected_state: str,
        next_state: str,
        patch: dict[str, Any],
        actor_id: str | None = None,
    ) -> dict[str, Any]:
        guarded = GUARDED_NEGOTIATION_PATCH_FIELDS.intersection(patch)
        if guarded:
            raise ValueError(
                f"guarded negotiation patch fields: {', '.join(sorted(guarded))}"
            )
        allowed = {
            "current_round",
            "selected_slot_json",
            "last_agent_error",
            "failure_reason",
            "completed_at",
            "finalize_status",
            "terminal_authority",
            "terminal_at",
            "terminal_reason",
            "terminal_event_revision_id",
        }
        unknown = set(patch) - allowed
        if unknown:
            raise ValueError(
                f"unsupported negotiation patch fields: {', '.join(sorted(unknown))}"
            )
        now = utc_now_iso()
        assignments = [hosted.sql_query("status=?", 'status=%s'), hosted.sql_query("updated_at=?", 'updated_at=%s')]
        values: list[Any] = [next_state, now]
        with self._connect() as conn:
            current_record = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            if current_record is None:
                raise KeyError(negotiation_id)
            if next_state in TERMINAL_NEGOTIATION_STATUSES:
                if "terminal_authority" not in patch:
                    assignments.append(hosted.sql_query("terminal_authority=?", 'terminal_authority=%s'))
                    values.append(actor_id or "system")
                if "terminal_at" not in patch:
                    assignments.append(hosted.sql_query("terminal_at=?", 'terminal_at=%s'))
                    values.append(now)
                if "terminal_reason" not in patch:
                    assignments.append(hosted.sql_query("terminal_reason=?", 'terminal_reason=%s'))
                    values.append(f"{next_state} terminal transition")
                if "terminal_event_revision_id" not in patch:
                    assignments.append(hosted.sql_query("terminal_event_revision_id=COALESCE(terminal_event_revision_id, ?)", 'terminal_event_revision_id=COALESCE(terminal_event_revision_id, %s)'))
                    values.append(current_record["event_revision_id"])
            for key, value in patch.items():
                assignments.append(hosted.sql_query(f"{key}=?", f'{key}=%s'))
                values.append(
                    _json(value)
                    if key.endswith("_json") and not isinstance(value, str)
                    else value
                )
            if next_state in TERMINAL_NEGOTIATION_STATUSES and "completed_at" not in patch:
                assignments.append(hosted.sql_query("completed_at=COALESCE(completed_at, ?)", 'completed_at=COALESCE(completed_at, %s)'))
                values.append(now)
            values.extend([negotiation_id, expected_state])
            cursor = conn.execute(
                hosted.sql_query(f"""
                UPDATE meeting_time_negotiations
                SET {", ".join(assignments)}
                WHERE negotiation_id=?
                  AND status=?
                """, f"\n            UPDATE meeting_time_negotiations\n            SET {', '.join(assignments)}\n            WHERE negotiation_id=%s\n              AND status=%s\n            "),
                values,
            )
            if int(cursor.rowcount or 0) != 1:
                row = conn.execute(
                    hosted.sql_query("SELECT status FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT status FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                    (negotiation_id,),
                ).fetchone()
                if row is None:
                    raise KeyError(negotiation_id)
                return {"ok": False, "reason": "state_conflict"}
            record = dict(
                conn.execute(
                    hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                    (negotiation_id,),
                ).fetchone()
            )
            self._record_negotiation_event(
                conn,
                negotiation_id=negotiation_id,
                event_type="STATE_TRANSITIONED",
                actor_type=(actor_id or "system").split(":", 1)[0]
                if ":" in (actor_id or "system")
                else "system",
                actor_id=actor_id or "system",
                prior_state=expected_state,
                next_state=next_state,
                payload={"patch": patch},
            )
            conn.commit()
            return {"ok": True, "record": record}

    def expire_negotiation_if_due(
        self,
        negotiation_id: str,
        *,
        owner: str,
        now_utc: datetime,
    ) -> dict[str, Any]:
        record = self.get_negotiation(negotiation_id)
        if record["status"] in TERMINAL_NEGOTIATION_STATUSES:
            return {"expired": False, "reason": "terminal", "record": record}
        expires_at = datetime.fromisoformat(
            str(record["expires_at_utc"]).replace("Z", "+00:00")
        )
        if now_utc.astimezone(timezone.utc) < expires_at:
            return {"expired": False, "reason": "not_due", "record": record}
        result = self.transition_negotiation_state(
            negotiation_id,
            expected_state=str(record["status"]),
            next_state="expired",
            patch={},
            actor_id=owner,
        )
        if not result["ok"]:
            return {
                "expired": False,
                "reason": result["reason"],
                "record": self.get_negotiation(negotiation_id),
            }
        with self._connect() as conn:
            self._record_negotiation_event(
                conn,
                negotiation_id=negotiation_id,
                event_type="CASE_EXPIRED",
                actor_type=owner.split(":", 1)[0] if ":" in owner else "system",
                actor_id=owner,
                prior_state=record["status"],
                next_state="expired",
                payload={"expires_at_utc": record["expires_at_utc"]},
            )
        return {"expired": True, "record": result["record"]}

    def add_candidate_slot(
        self,
        negotiation_id: str,
        *,
        proposed_by_user_id: str,
        round_number: int,
        start_time: str,
        end_time: str,
        timezone_name: str,
        source_text: str | None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        slot_id = _hash_id(
            "slot",
            [
                "meeting_time_slot:v1",
                negotiation_id,
                start_time,
                end_time,
                timezone_name,
            ],
        )
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_time_candidate_slots(
                    slot_id, negotiation_id, proposed_by_user_id, round_number,
                    start_time, end_time, timezone, source_text, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'candidate', ?)
                """, """
                INSERT INTO meeting_time_candidate_slots(
                    slot_id, negotiation_id, proposed_by_user_id, round_number,
                    start_time, end_time, timezone, source_text, status, created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'candidate', %s)
                """),
                (
                    slot_id,
                    negotiation_id,
                    proposed_by_user_id,
                    int(round_number),
                    start_time,
                    end_time,
                    timezone_name,
                    source_text,
                    now,
                ),
            )
            self._record_negotiation_event(
                conn,
                negotiation_id=negotiation_id,
                event_type="SLOT_PROPOSED",
                actor_type="participant",
                actor_id=proposed_by_user_id,
                payload={
                    "slot_id": slot_id,
                    "start_time": start_time,
                    "end_time": end_time,
                },
            )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_candidate_slots WHERE slot_id=?", 'SELECT * FROM meeting_time_candidate_slots WHERE slot_id=%s'),
                (slot_id,),
            ).fetchone()
        return dict(row)

    def list_candidate_slots(self, negotiation_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_candidate_slots
                WHERE negotiation_id=?
                ORDER BY round_number, created_at, slot_id
                """, """
                SELECT * FROM meeting_time_candidate_slots
                WHERE negotiation_id=%s
                ORDER BY round_number, created_at, slot_id
                """),
                (negotiation_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_votes_for_slot(
        self,
        *,
        negotiation_id: str,
        slot_id: str,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiation_votes
                WHERE negotiation_id=? AND slot_id=?
                ORDER BY created_at, vote_id
                """, """
                SELECT * FROM meeting_time_negotiation_votes
                WHERE negotiation_id=%s AND slot_id=%s
                ORDER BY created_at, vote_id
                """),
                (negotiation_id, slot_id),
            ).fetchall()
        return [dict(row) for row in rows]

    def update_negotiation_participant_response(
        self,
        *,
        negotiation_id: str,
        attendee_user_id: str,
        latest_response_status: str,
        latest_slot_id: str | None = None,
        delivery_status: str | None = None,
        contacted: bool = False,
        responded: bool = True,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_negotiation_participants
                SET latest_response_status=?,
                    latest_slot_id=COALESCE(?, latest_slot_id),
                    delivery_status=COALESCE(?, delivery_status),
                    last_contacted_at=CASE WHEN ? THEN ? ELSE last_contacted_at END,
                    last_response_at=CASE WHEN ? THEN ? ELSE last_response_at END,
                    updated_at=?
                WHERE negotiation_id=? AND attendee_user_id=?
                """, """
                UPDATE meeting_time_negotiation_participants
                SET latest_response_status=%s,
                    latest_slot_id=COALESCE(%s, latest_slot_id),
                    delivery_status=COALESCE(%s, delivery_status),
                    last_contacted_at=CASE WHEN %s THEN %s ELSE last_contacted_at END,
                    last_response_at=CASE WHEN %s THEN %s ELSE last_response_at END,
                    updated_at=%s
                WHERE negotiation_id=%s AND attendee_user_id=%s
                """),
                (
                    latest_response_status,
                    latest_slot_id,
                    delivery_status,
                    1 if contacted else 0,
                    now,
                    1 if responded else 0,
                    now,
                    now,
                    negotiation_id,
                    attendee_user_id,
                ),
            )
            row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiation_participants
                WHERE negotiation_id=? AND attendee_user_id=?
                """, """
                SELECT * FROM meeting_time_negotiation_participants
                WHERE negotiation_id=%s AND attendee_user_id=%s
                """),
                (negotiation_id, attendee_user_id),
            ).fetchone()
        if row is None:
            raise KeyError(f"{negotiation_id}:{attendee_user_id}")
        return dict(row)

    def required_participants_have_yes(
        self,
        *,
        negotiation_id: str,
        slot_id: str,
    ) -> bool:
        slot = self.get_candidate_slot(slot_id)
        participants = self.list_negotiation_participants(negotiation_id)
        required_ids = {
            str(item["attendee_user_id"])
            for item in participants
            if int(item["required_for_consent"] or 0) == 1
        }
        votes = self.list_votes_for_slot(negotiation_id=negotiation_id, slot_id=slot_id)
        yes_ids = {
            str(item["attendee_user_id"]) for item in votes if item["vote"] == "yes"
        }
        yes_ids.add(str(slot["proposed_by_user_id"]))
        return bool(required_ids) and required_ids.issubset(yes_ids)

    def reserve_outbound_message(
        self,
        *,
        negotiation_id: str,
        message_type: str,
        participant_user_id: str,
        payload: dict[str, Any],
        slot_id: str | None = None,
        round_number: int | None = None,
        agent_trace_ref: str | None = None,
    ) -> dict[str, Any]:
        message_event_id = _hash_id(
            "out",
            [
                "meeting_time_outbound:v1",
                negotiation_id,
                message_type,
                participant_user_id,
                slot_id,
                round_number,
            ],
            length=32,
        )
        now = utc_now_iso()
        with self._connect() as conn:
            try:
                conn.execute(
                    hosted.sql_query("""
                    INSERT INTO meeting_time_negotiation_messages(
                        message_event_id, negotiation_id, direction,
                        participant_user_id, message_channel, message_id,
                        message_type, payload_json, agent_trace_ref, created_at
                    )
                    VALUES (?, ?, 'outbound', ?, 'feishu', NULL, ?, ?, ?, ?)
                    """, """
                    INSERT INTO meeting_time_negotiation_messages(
                        message_event_id, negotiation_id, direction,
                        participant_user_id, message_channel, message_id,
                        message_type, payload_json, agent_trace_ref, created_at
                    )
                    VALUES (%s, %s, 'outbound', %s, 'feishu', NULL, %s, %s, %s, %s)
                    """),
                    (
                        message_event_id,
                        negotiation_id,
                        participant_user_id,
                        message_type,
                        _json(payload),
                        agent_trace_ref,
                        now,
                    ),
                )
                reserved = True
                self._record_negotiation_event(
                    conn,
                    negotiation_id=negotiation_id,
                    event_type="OUTBOUND_RESERVED",
                    actor_type="agent",
                    actor_id="meeting-time-negotiator",
                    payload={
                        "message_event_id": message_event_id,
                        "message_type": message_type,
                        "participant_user_id": participant_user_id,
                    },
                )
            except hosted.integrity_errors():
                reserved = False
            row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiation_messages
                WHERE message_event_id=?
                """, """
                SELECT * FROM meeting_time_negotiation_messages
                WHERE message_event_id=%s
                """),
                (message_event_id,),
            ).fetchone()
        return {"reserved": reserved, "message": dict(row)}

    def mark_outbound_message_sent(
        self,
        *,
        message_event_id: str,
        provider_message_id: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_negotiation_messages
                SET message_id=?
                WHERE message_event_id=? AND direction='outbound'
                """, """
                UPDATE meeting_time_negotiation_messages
                SET message_id=%s
                WHERE message_event_id=%s AND direction='outbound'
                """),
                (provider_message_id, message_event_id),
            )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiation_messages WHERE message_event_id=?", 'SELECT * FROM meeting_time_negotiation_messages WHERE message_event_id=%s'),
                (message_event_id,),
            ).fetchone()
            if row is None:
                raise KeyError(message_event_id)
            self._record_negotiation_event(
                conn,
                negotiation_id=row["negotiation_id"],
                event_type="OUTBOUND_SENT",
                actor_type="agent",
                actor_id="meeting-time-negotiator",
                payload={
                    "message_event_id": message_event_id,
                    "message_id": provider_message_id,
                    "sent_at": now,
                },
            )
        return dict(row)

    def get_negotiation_message(self, message_event_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiation_messages WHERE message_event_id=?", 'SELECT * FROM meeting_time_negotiation_messages WHERE message_event_id=%s'),
                (message_event_id,),
            ).fetchone()
        if row is None:
            raise KeyError(message_event_id)
        return dict(row)

    def get_outbound_negotiation_message_by_provider_id(
        self,
        *,
        provider_message_id: str,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiation_messages
                WHERE direction='outbound'
                  AND message_channel='feishu'
                  AND message_id=?
                """, """
                SELECT * FROM meeting_time_negotiation_messages
                WHERE direction='outbound'
                  AND message_channel='feishu'
                  AND message_id=%s
                """),
                (provider_message_id,),
            ).fetchone()
        if row is None:
            raise KeyError(provider_message_id)
        return dict(row)

    def record_inbound_reply_rejected(
        self,
        *,
        negotiation_id: str,
        participant_user_id: str,
        reason: str,
        message_id: str | None = None,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            return self._record_negotiation_event(
                conn,
                negotiation_id=negotiation_id,
                event_type="INBOUND_REJECTED",
                actor_type="participant",
                actor_id=participant_user_id,
                payload={"reason": reason, "message_id": message_id},
            )

    def record_inbound_reply_accepted(
        self,
        *,
        negotiation_id: str,
        participant_user_id: str,
        message_id: str,
        message_type: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        message_event_id = _hash_id(
            "in",
            [
                "meeting_time_inbound:v1",
                negotiation_id,
                participant_user_id,
                message_id,
            ],
            length=32,
        )
        now = utc_now_iso()
        with self._connect() as conn:
            inserted = conn.execute(
                hosted.sql_query("""
                INSERT OR IGNORE INTO meeting_time_negotiation_messages(
                    message_event_id, negotiation_id, direction,
                    participant_user_id, message_channel, message_id,
                    message_type, payload_json, agent_trace_ref, created_at
                )
                VALUES (?, ?, 'inbound', ?, 'feishu', ?, ?, ?, NULL, ?)
                """, """
                INSERT INTO meeting_time_negotiation_messages(
                    message_event_id, negotiation_id, direction,
                    participant_user_id, message_channel, message_id,
                    message_type, payload_json, agent_trace_ref, created_at
                )
                VALUES (%s, %s, 'inbound', %s, 'feishu', %s, %s, %s, NULL, %s) ON CONFLICT DO NOTHING"""),
                (
                    message_event_id,
                    negotiation_id,
                    participant_user_id,
                    message_id,
                    message_type,
                    _json(payload),
                    now,
                ),
            ).rowcount
            if inserted:
                self._record_negotiation_event(
                    conn,
                    negotiation_id=negotiation_id,
                    event_type="INBOUND_ACCEPTED",
                    actor_type="participant",
                    actor_id=participant_user_id,
                    payload={
                        "message_event_id": message_event_id,
                        "message_id": message_id,
                        "agent_profile_id": payload.get("agent_profile_id"),
                        "agent_session_id": payload.get("agent_session_id"),
                    },
                )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiation_messages WHERE message_event_id=?", 'SELECT * FROM meeting_time_negotiation_messages WHERE message_event_id=%s'),
                (message_event_id,),
            ).fetchone()
        result = dict(row)
        result["_inserted"] = bool(inserted)
        return result

    def record_vote(
        self,
        *,
        negotiation_id: str,
        slot_id: str,
        attendee_user_id: str,
        vote: str,
        alternative_slot_id: str | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        vote_id = _hash_id(
            "vote",
            ["meeting_time_vote:v1", negotiation_id, slot_id, attendee_user_id],
        )
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_time_negotiation_votes(
                    vote_id, negotiation_id, slot_id, attendee_user_id, vote,
                    alternative_slot_id, note, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, """
                INSERT INTO meeting_time_negotiation_votes(
                    vote_id, negotiation_id, slot_id, attendee_user_id, vote,
                    alternative_slot_id, note, created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """),
                (
                    vote_id,
                    negotiation_id,
                    slot_id,
                    attendee_user_id,
                    vote,
                    alternative_slot_id,
                    note,
                    now,
                ),
            )
            self._record_negotiation_event(
                conn,
                negotiation_id=negotiation_id,
                event_type="VOTE_RECORDED",
                actor_type="participant",
                actor_id=attendee_user_id,
                payload={
                    "slot_id": slot_id,
                    "vote": vote,
                    "alternative_slot_id": alternative_slot_id,
                },
            )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiation_votes WHERE vote_id=?", 'SELECT * FROM meeting_time_negotiation_votes WHERE vote_id=%s'),
                (vote_id,),
            ).fetchone()
        return dict(row)

    def get_candidate_slot(self, slot_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_candidate_slots WHERE slot_id=?", 'SELECT * FROM meeting_time_candidate_slots WHERE slot_id=%s'),
                (slot_id,),
            ).fetchone()
        if row is None:
            raise KeyError(slot_id)
        return dict(row)

    def verify_negotiation_finalization(
        self,
        *,
        negotiation_id: str,
        selected_slot_id: str,
        decision_source: str,
        requested_by_user_id: str,
    ) -> dict[str, Any]:
        negotiation = self.get_negotiation(negotiation_id)
        if decision_source == "requester_final_decision":
            if requested_by_user_id != negotiation["creator_user_id"]:
                raise ValueError("requester_final_decision requires requester identity")
            return {"ok": True, "decision_source": decision_source}
        slot = self.get_candidate_slot(selected_slot_id)
        if slot["negotiation_id"] != negotiation_id:
            raise ValueError("selected slot does not belong to negotiation")
        if decision_source != "consent":
            raise ValueError("invalid decision_source")
        participants = self.list_negotiation_participants(negotiation_id)
        required_ids = {
            str(item["attendee_user_id"])
            for item in participants
            if int(item["required_for_consent"] or 0) == 1
        }
        if not required_ids:
            raise ValueError("no required participants for consent")
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT attendee_user_id, vote FROM meeting_time_negotiation_votes
                WHERE negotiation_id=? AND slot_id=?
                """, """
                SELECT attendee_user_id, vote FROM meeting_time_negotiation_votes
                WHERE negotiation_id=%s AND slot_id=%s
                """),
                (negotiation_id, selected_slot_id),
            ).fetchall()
        yes_ids = {str(row["attendee_user_id"]) for row in rows if row["vote"] == "yes"}
        trigger_ids = set(
            json.loads(str(negotiation["trigger_attendee_user_ids_json"] or "[]"))
        )
        trigger_satisfied = {
            user_id
            for user_id in trigger_ids
            if user_id == slot["proposed_by_user_id"] or user_id in yes_ids
        }
        missing_yes = sorted(
            required_ids - yes_ids - {str(slot["proposed_by_user_id"])}
        )
        missing_trigger = sorted(trigger_ids - trigger_satisfied)
        if missing_yes or missing_trigger:
            raise ValueError(
                "consent finalization requires all required participant yes votes"
            )
        return {
            "ok": True,
            "decision_source": decision_source,
            "required_participants": sorted(required_ids),
        }

    def create_finalize_attempt(
        self,
        *,
        negotiation_id: str,
        selected_slot_id: str,
        decision_source: str,
        requested_by_user_id: str,
        calendar_update_payload: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now_iso()
        selected_slot = None
        slot_start_time = ""
        slot_end_time = ""
        slot_timezone = ""
        with self._connect() as conn:
            negotiation = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            if negotiation is None:
                raise KeyError(negotiation_id)
            if not selected_slot_id:
                if decision_source == "requester_final_decision":
                    selected_slot_id = f"requester-final:{str(negotiation['negotiation_id'])}"
                else:
                    raise ValueError("selected_slot_id is required")
            try:
                row = conn.execute(
                    hosted.sql_query("SELECT * FROM meeting_time_candidate_slots WHERE slot_id=?", 'SELECT * FROM meeting_time_candidate_slots WHERE slot_id=%s'),
                    (selected_slot_id,),
                ).fetchone()
            except Exception:
                row = None
            if row is not None:
                selected_slot = dict(row)
                if str(selected_slot.get("negotiation_id") or "") != negotiation_id:
                    raise ValueError("selected slot does not belong to negotiation")
                slot_start_time = str(selected_slot.get("start_time") or "")
                slot_end_time = str(selected_slot.get("end_time") or "")
                slot_timezone = str(selected_slot.get("timezone") or "")
            elif decision_source == "requester_final_decision":
                payload = negotiation.get("selected_slot_json") or "{}"
                try:
                    selected_slot_payload = json.loads(str(payload))
                except json.JSONDecodeError:
                    selected_slot_payload = {}
                if not isinstance(selected_slot_payload, dict):
                    selected_slot_payload = {}
                slot_start_time = str(selected_slot_payload.get("start_time") or "")
                slot_end_time = str(selected_slot_payload.get("end_time") or "")
                slot_timezone = str(selected_slot_payload.get("timezone") or "")
                if not slot_start_time or not slot_end_time:
                    slot_start_time = str(negotiation.get("original_start_time") or "")
                    slot_end_time = str(negotiation.get("original_end_time") or "")
                    slot_timezone = str(negotiation.get("timezone") or "UTC")
                if not slot_start_time or not slot_end_time or not slot_timezone:
                    raise ValueError("cannot derive original slot for requester final decision")
            else:
                raise KeyError(selected_slot_id)
            key = hashlib.sha256(
                _canonical_json_array(
                    [
                        "meeting_time_finalize:v1",
                        negotiation_id,
                        negotiation["event_revision_id"],
                        selected_slot_id,
                        decision_source,
                        slot_start_time,
                        slot_end_time,
                    ]
                ).encode("utf-8")
            ).hexdigest()
            attempt_id = _hash_id(
                "fin", ["meeting_time_finalize_attempt:v1", key], length=32
            )
            conn.execute(
                hosted.sql_query("""
                INSERT INTO meeting_time_finalize_attempts(
                    finalize_attempt_id, finalize_idempotency_key, negotiation_id,
                    event_revision_id, selected_slot_id, decision_source,
                    requested_by_user_id, calendar_update_payload_json, status,
                    next_retry_at, calendar_update_result_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', NULL, NULL, ?, ?)
                ON CONFLICT(finalize_idempotency_key) DO NOTHING
                """, """
                INSERT INTO meeting_time_finalize_attempts(
                    finalize_attempt_id, finalize_idempotency_key, negotiation_id,
                    event_revision_id, selected_slot_id, decision_source,
                    requested_by_user_id, calendar_update_payload_json, status,
                    next_retry_at, calendar_update_result_json, created_at, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'pending', NULL, NULL, %s, %s)
                ON CONFLICT(finalize_idempotency_key) DO NOTHING
                """),
                (
                    attempt_id,
                    key,
                    negotiation_id,
                    negotiation["event_revision_id"],
                    selected_slot_id,
                    decision_source,
                    requested_by_user_id,
                    _json(calendar_update_payload),
                    now,
                    now,
                ),
            )
            self._record_negotiation_event(
                conn,
                negotiation_id=negotiation_id,
                event_type="FINALIZE_ATTEMPTED",
                actor_type="requester",
                actor_id=requested_by_user_id,
                payload={
                    "selected_slot_id": selected_slot_id,
                    "decision_source": decision_source,
                },
            )
            row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_finalize_attempts
                WHERE finalize_idempotency_key=?
                """, """
                SELECT * FROM meeting_time_finalize_attempts
                WHERE finalize_idempotency_key=%s
                """),
                (key,),
            ).fetchone()
        return dict(row)

    def set_negotiation_finalize_attempt(
        self,
        negotiation_id: str,
        finalize_attempt_id: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            exists = conn.execute(
                hosted.sql_query("""
                SELECT 1 FROM meeting_time_finalize_attempts
                WHERE finalize_attempt_id=? AND negotiation_id=?
                """, """
                SELECT 1 FROM meeting_time_finalize_attempts
                WHERE finalize_attempt_id=%s AND negotiation_id=%s
                """),
                (finalize_attempt_id, negotiation_id),
            ).fetchone()
            if exists is None:
                raise ValueError("finalize_attempt_id does not exist for negotiation")
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_negotiations
                SET finalize_attempt_id=?, updated_at=?
                WHERE negotiation_id=?
                """, """
                UPDATE meeting_time_negotiations
                SET finalize_attempt_id=%s, updated_at=%s
                WHERE negotiation_id=%s
                """),
                (finalize_attempt_id, now, negotiation_id),
            )
        return self.get_negotiation(negotiation_id)

    def mark_negotiation_finalization_failed(
        self,
        negotiation_id: str,
        *,
        failure_reason: str,
        finalize_status: str = "failed_permanent",
        terminal_reason: str | None = None,
        terminal_authority: str | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("SELECT status FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT status FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            if row is None:
                raise KeyError(negotiation_id)
            prior_state = row["status"]
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_negotiations
                SET status='failed',
                    failure_reason=?,
                    finalize_status=?,
                    terminal_authority=COALESCE(terminal_authority, ?),
                    terminal_reason=COALESCE(terminal_reason, ?),
                    terminal_at=COALESCE(terminal_at, ?),
                    terminal_event_revision_id=COALESCE(terminal_event_revision_id, event_revision_id),
                    completed_at=COALESCE(completed_at, ?),
                    updated_at=?
                WHERE negotiation_id=?
                """, """
                UPDATE meeting_time_negotiations
                SET status='failed',
                    failure_reason=%s,
                    finalize_status=%s,
                    terminal_authority=COALESCE(terminal_authority, %s),
                    terminal_reason=COALESCE(terminal_reason, %s),
                    terminal_at=COALESCE(terminal_at, %s),
                    terminal_event_revision_id=COALESCE(terminal_event_revision_id, event_revision_id),
                    completed_at=COALESCE(completed_at, %s),
                    updated_at=%s
                WHERE negotiation_id=%s
                """),
                (
                    failure_reason,
                    finalize_status,
                    terminal_authority or "system:meeting-finalizer",
                    terminal_reason or "finalization failed",
                    now,
                    now,
                    now,
                    negotiation_id,
                ),
            )
            updated = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_negotiations WHERE negotiation_id=?", 'SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s'),
                (negotiation_id,),
            ).fetchone()
            self._record_negotiation_event(
                conn,
                negotiation_id=negotiation_id,
                event_type="STATE_TRANSITIONED",
                actor_type="system",
                actor_id="meeting-finalizer",
                prior_state=prior_state,
                next_state="failed",
                payload={
                    "failure_reason": failure_reason,
                    "finalize_status": finalize_status,
                },
            )
        return dict(updated)

    def mark_finalize_attempt_failed(
        self,
        finalize_attempt_id: str,
        *,
        retryable: bool,
        detail: dict[str, Any],
        next_retry_at: datetime | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        next_retry_iso = (
            next_retry_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
            if next_retry_at is not None
            else None
        )
        if retryable and next_retry_iso is None:
            raise ValueError("retryable finalize failures require next_retry_at")
        status = (
            "calendar_update_failed_retryable"
            if retryable
            else "calendar_update_failed_permanent"
        )
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_finalize_attempts
                SET status=?, next_retry_at=?, calendar_update_result_json=?, updated_at=?
                WHERE finalize_attempt_id=?
                """, """
                UPDATE meeting_time_finalize_attempts
                SET status=%s, next_retry_at=%s, calendar_update_result_json=%s, updated_at=%s
                WHERE finalize_attempt_id=%s
                """),
                (status, next_retry_iso, _json(detail), now, finalize_attempt_id),
            )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_finalize_attempts WHERE finalize_attempt_id=?", 'SELECT * FROM meeting_time_finalize_attempts WHERE finalize_attempt_id=%s'),
                (finalize_attempt_id,),
            ).fetchone()
            if row is None:
                raise KeyError(finalize_attempt_id)
            self._record_negotiation_event(
                conn,
                negotiation_id=row["negotiation_id"],
                event_type="CALENDAR_UPDATE_FAILED",
                actor_type="system",
                actor_id="meeting-finalizer",
                payload={
                    "finalize_attempt_id": finalize_attempt_id,
                    "retryable": retryable,
                },
            )
        return dict(row)

    def mark_finalize_attempt_started(self, finalize_attempt_id: str) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            updated = conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_finalize_attempts
                SET status='calendar_update_started', updated_at=?
                WHERE finalize_attempt_id=?
                  AND status IN ('pending', 'calendar_update_failed_retryable')
                """, """
                UPDATE meeting_time_finalize_attempts
                SET status='calendar_update_started', updated_at=%s
                WHERE finalize_attempt_id=%s
                  AND status IN ('pending', 'calendar_update_failed_retryable')
                """),
                (now, finalize_attempt_id),
            )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_finalize_attempts WHERE finalize_attempt_id=?", 'SELECT * FROM meeting_time_finalize_attempts WHERE finalize_attempt_id=%s'),
                (finalize_attempt_id,),
            ).fetchone()
            if row is not None and updated.rowcount > 0:
                self._record_negotiation_event(
                    conn,
                    negotiation_id=row["negotiation_id"],
                    event_type="CALENDAR_UPDATE_STARTED",
                    actor_type="system",
                    actor_id="meeting-finalizer",
                    payload={"finalize_attempt_id": finalize_attempt_id},
                )
        if row is None:
            raise KeyError(finalize_attempt_id)
        return dict(row)

    def mark_finalize_attempt_succeeded(
        self,
        finalize_attempt_id: str,
        *,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_finalize_attempts
                SET status='calendar_update_succeeded',
                    calendar_update_result_json=?,
                    next_retry_at=NULL,
                    updated_at=?
                WHERE finalize_attempt_id=?
                """, """
                UPDATE meeting_time_finalize_attempts
                SET status='calendar_update_succeeded',
                    calendar_update_result_json=%s,
                    next_retry_at=NULL,
                    updated_at=%s
                WHERE finalize_attempt_id=%s
                """),
                (_json(result), now, finalize_attempt_id),
            )
            row = conn.execute(
                hosted.sql_query("SELECT * FROM meeting_time_finalize_attempts WHERE finalize_attempt_id=?", 'SELECT * FROM meeting_time_finalize_attempts WHERE finalize_attempt_id=%s'),
                (finalize_attempt_id,),
            ).fetchone()
            if row is None:
                raise KeyError(finalize_attempt_id)
            conn.execute(
                hosted.sql_query("""
                UPDATE meeting_time_negotiations
                SET finalize_status='succeeded',
                    finalize_attempt_id=?,
                    updated_at=?
                WHERE negotiation_id=?
                """, """
                UPDATE meeting_time_negotiations
                SET finalize_status='succeeded',
                    finalize_attempt_id=%s,
                    updated_at=%s
                WHERE negotiation_id=%s
                """),
                (finalize_attempt_id, now, row["negotiation_id"]),
            )
            self._record_negotiation_event(
                conn,
                negotiation_id=row["negotiation_id"],
                event_type="CALENDAR_UPDATE_SUCCEEDED",
                actor_type="system",
                actor_id="meeting-finalizer",
                payload={"finalize_attempt_id": finalize_attempt_id, "effectResult":result},
            )
        return dict(row)

    def finalize_attempt_retry_due(
        self,
        finalize_attempt_id: str,
        *,
        now_utc: datetime,
    ) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("SELECT status, next_retry_at FROM meeting_time_finalize_attempts WHERE finalize_attempt_id=?", 'SELECT status, next_retry_at FROM meeting_time_finalize_attempts WHERE finalize_attempt_id=%s'),
                (finalize_attempt_id,),
            ).fetchone()
        if row is None:
            raise KeyError(finalize_attempt_id)
        if (
            row["status"] != "calendar_update_failed_retryable"
            or row["next_retry_at"] is None
        ):
            return False
        next_retry = datetime.fromisoformat(
            str(row["next_retry_at"]).replace("Z", "+00:00")
        )
        return now_utc.astimezone(timezone.utc) >= next_retry

    def list_operation_monitors(
        self, *, workspace_id: str, limit: int
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT m.*,
                       COUNT(t.delivery_task_id) AS pending_delivery_tasks
                FROM meeting_rsvp_monitors m
                LEFT JOIN meeting_rsvp_delivery_tasks t
                  ON t.monitor_id = m.monitor_id
                 AND t.status IN ('pending', 'failed_retryable')
                WHERE m.workspace_id=?
                  AND (
                    m.status IN ('pending_start', 'active', 'error', 'complete')
                    OR t.delivery_task_id IS NOT NULL
                  )
                GROUP BY m.monitor_id
                ORDER BY m.updated_at DESC
                LIMIT ?
                """, """
                SELECT m.*,
                       COUNT(t.delivery_task_id) AS pending_delivery_tasks
                FROM meeting_rsvp_monitors m
                LEFT JOIN meeting_rsvp_delivery_tasks t
                  ON t.monitor_id = m.monitor_id
                 AND t.status IN ('pending', 'failed_retryable')
                WHERE m.workspace_id=%s
                  AND (
                    m.status IN ('pending_start', 'active', 'error', 'complete')
                    OR t.delivery_task_id IS NOT NULL
                  )
                GROUP BY m.monitor_id
                ORDER BY m.updated_at DESC
                LIMIT %s
                """),
                (workspace_id, int(limit)),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_operation_delivery_tasks(
        self,
        *,
        workspace_id: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_rsvp_delivery_tasks
                WHERE workspace_id=?
                  AND status IN ('pending', 'failed_retryable', 'failed_permanent')
                ORDER BY updated_at DESC
                LIMIT ?
                """, """
                SELECT * FROM meeting_rsvp_delivery_tasks
                WHERE workspace_id=%s
                  AND status IN ('pending', 'failed_retryable', 'failed_permanent')
                ORDER BY updated_at DESC
                LIMIT %s
                """),
                (workspace_id, int(limit)),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_operation_negotiations(
        self,
        *,
        workspace_id: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiations
                WHERE workspace_id=?
                ORDER BY updated_at DESC
                LIMIT ?
                """, """
                SELECT * FROM meeting_time_negotiations
                WHERE workspace_id=%s
                ORDER BY updated_at DESC
                LIMIT %s
                """),
                (workspace_id, int(limit)),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_negotiation_for_workspace(
        self,
        negotiation_id: str,
        *,
        workspace_id: str,
        organization_id: str | None = None,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                hosted.sql_query("""
                SELECT * FROM meeting_time_negotiations
                WHERE negotiation_id=? AND workspace_id=?
                """, """
                SELECT * FROM meeting_time_negotiations
                WHERE negotiation_id=%s AND workspace_id=%s
                """),
                (negotiation_id, workspace_id),
            ).fetchone()
        if row is None or (row["workflow_binding_json"] and row["organization_id"] != organization_id):
            raise KeyError(negotiation_id)
        return dict(row)


    def apply_core_clarification(
        self,
        conn,
        *,
        negotiation_id,
        participant_id,
        round_number,
        slot,
        event_id,
        input_hash,
    ):
        """Joined bounded operation, using existing slot/participant/domain owners."""
        if not hosted.is_postgres(conn) or not hosted.in_transaction(conn):
            raise ValueError("core clarification requires joined PG transaction")
        case = conn.execute(
            "SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s FOR UPDATE",
            (negotiation_id,),
        ).fetchone()
        if (
            case is None
            or case["status"] != "pending_decliner_input"
            or int(case["current_round"]) + 1 != round_number
        ):
            raise ValueError("meeting state changed")
        slot_id = _hash_id(
            "slot",
            [
                "meeting_time_slot:v1",
                negotiation_id,
                slot["start_time"],
                slot["end_time"],
                slot["timezone"],
            ],
        )
        conn.execute(
            "INSERT INTO meeting_time_candidate_slots(slot_id,negotiation_id,proposed_by_user_id,round_number,start_time,end_time,timezone,source_text,status,created_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,'candidate',%s)",
            (
                slot_id,
                negotiation_id,
                participant_id,
                round_number,
                slot["start_time"],
                slot["end_time"],
                slot["timezone"],
                "structured clarification",
                utc_now_iso(),
            ),
        )
        conn.execute(
            "UPDATE meeting_time_negotiation_participants SET latest_response_status='proposed_slot',latest_slot_id=%s,last_response_at=%s WHERE negotiation_id=%s AND attendee_user_id=%s",
            (slot_id, utc_now_iso(), negotiation_id, participant_id),
        )
        conn.execute(
            "UPDATE meeting_time_negotiations SET status='collecting_votes',current_round=%s,updated_at=%s WHERE negotiation_id=%s",
            (round_number, utc_now_iso(), negotiation_id),
        )
        self._record_negotiation_event(
            conn,
            negotiation_id=negotiation_id,
            event_type="SLOT_PROPOSED",
            actor_type="participant",
            actor_id=participant_id,
            payload=dict(
                slot_id=slot_id,
                **slot,
                clarification_event=event_id,
                reply_input_hash=input_hash,
            ),
        )
        self._record_negotiation_event(
            conn,
            negotiation_id=negotiation_id,
            event_type="STATE_TRANSITIONED",
            actor_type="system",
            actor_id="core-clarification",
            prior_state="pending_decliner_input",
            next_state="collecting_votes",
            payload={"current_round": round_number},
        )


    def present_core_decision_frontier(self, conn, *, negotiation_id, expected_input_hash):
        """Publish the current planner frontier within the caller's fenced transaction."""
        if not hosted.is_postgres(conn) or not hosted.in_transaction(conn):
            raise ValueError('joined PG frontier transaction required')
        case = conn.execute('SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s FOR UPDATE',
                            (negotiation_id,)).fetchone()
        if case is None or case['status'] != 'collecting_votes':
            raise ValueError('meeting state changed')
        conn.execute('SELECT 1 FROM meeting_rsvp_attendees WHERE monitor_id=%s FOR UPDATE', (case['monitor_id'],)).fetchall()
        conn.execute('SELECT 1 FROM meeting_time_negotiation_participants WHERE negotiation_id=%s FOR UPDATE', (negotiation_id,)).fetchall()
        conn.execute('SELECT 1 FROM meeting_time_candidate_slots WHERE negotiation_id=%s FOR UPDATE', (negotiation_id,)).fetchall()
        conn.execute('SELECT 1 FROM meeting_time_negotiation_votes WHERE negotiation_id=%s FOR UPDATE', (negotiation_id,)).fetchall()
        from .decision_planning import form_decision_frontier
        frontier = form_decision_frontier(self.decision_planning_basis(negotiation_id, connection=conn))
        if (frontier.input_hash != expected_input_hash or not frontier.decision_frontier
            or frontier.sufficient_progress_disposition != 'PRESENT_FRONTIER'):
            raise ValueError('meeting planner basis changed')
        self._record_negotiation_event(conn, negotiation_id=negotiation_id,
            event_type='DECISION_FRONTIER_PRESENTED', actor_type='system', actor_id='core:meeting',
            payload={'planner_version':frontier.planner_version, 'input_hash':frontier.input_hash,
                     'event_revision_id':frontier.event_revision_id,
                     'decision_frontier':[item.option_id for item in frontier.decision_frontier]})
        conn.execute("UPDATE meeting_time_negotiations SET status='awaiting_requester_decision',updated_at=%s WHERE negotiation_id=%s AND status='collecting_votes'",
                     (utc_now_iso(), negotiation_id))
        self._record_negotiation_event(conn, negotiation_id=negotiation_id,
            event_type='STATE_TRANSITIONED', actor_type='system', actor_id='core:meeting',
            prior_state='collecting_votes', next_state='awaiting_requester_decision', payload={})

    def apply_core_meeting_reply(self, conn, *, negotiation_id, participant_id,
                                response, event_id, expected_state):
        """Join an accepted structured answer to the existing meeting domain."""
        if not hosted.is_postgres(conn) or not hosted.in_transaction(conn):
            raise ValueError('joined PG meeting reply required')
        case = conn.execute('SELECT * FROM meeting_time_negotiations WHERE negotiation_id=%s FOR UPDATE',
                            (negotiation_id,)).fetchone()
        if case is None or case['status'] != expected_state:
            raise ValueError('meeting state changed')
        participant = conn.execute("""SELECT * FROM meeting_time_negotiation_participants
            WHERE negotiation_id=%s AND attendee_user_id=%s""", (negotiation_id,participant_id)).fetchone()
        if participant is None:
            raise PermissionError('meeting participant required')
        if 'slot' in response:
            if participant_id != case['declined_attendee_user_id']:
                raise PermissionError('decliner proposal required')
            self.apply_core_clarification(conn,negotiation_id=negotiation_id,
                participant_id=participant_id,round_number=int(case['current_round'])+1,
                slot=response['slot'],event_id=event_id,input_hash=_hash_id('reply',[event_id]))
            return
        if expected_state != 'collecting_votes':
            raise ValueError('meeting is not collecting votes')
        if response.get('slot_id') == 'original':
            if response.get('availability') not in ('available', 'unavailable'):
                raise ValueError('original availability required')
            self._record_negotiation_event(conn, negotiation_id=negotiation_id,
                event_type='ORIGINAL_AVAILABILITY_RECORDED', actor_type='participant',
                actor_id=participant_id, payload=dict(participant_id=participant_id,
                    availability=response['availability'].upper(), event_id=event_id))
            return
        candidate = conn.execute("""SELECT * FROM meeting_time_candidate_slots
            WHERE negotiation_id=%s AND slot_id=%s""",(negotiation_id,response['slot_id'])).fetchone()
        if candidate is None or candidate['round_number'] != case['current_round']:
            raise PermissionError('current meeting slot required')
        vote_id = _hash_id('vote',['meeting_time_vote:v1',negotiation_id,response['slot_id'],participant_id])
        now = utc_now_iso()
        conn.execute("""INSERT INTO meeting_time_negotiation_votes
            (vote_id,negotiation_id,slot_id,attendee_user_id,vote,alternative_slot_id,note,created_at)
            VALUES(%s,%s,%s,%s,%s,NULL,NULL,%s)""",
            (vote_id,negotiation_id,response['slot_id'],participant_id,response['vote'],now))
        conn.execute("""UPDATE meeting_time_negotiation_participants
            SET latest_response_status=%s,latest_slot_id=%s,last_response_at=%s
            WHERE negotiation_id=%s AND attendee_user_id=%s""",
            ('accepted_slot' if response['vote']=='yes' else 'declined_slot',response['slot_id'],now,negotiation_id,participant_id))
        self._record_negotiation_event(conn,negotiation_id=negotiation_id,event_type='VOTE_RECORDED',
            actor_type='participant',actor_id=participant_id,
            payload=dict(slot_id=response['slot_id'],vote=response['vote'],event_id=event_id))
        required = conn.execute("""SELECT attendee_user_id FROM meeting_time_negotiation_participants
            WHERE negotiation_id=%s AND required_for_consent=1""",(negotiation_id,)).fetchall()
        votes = conn.execute("""SELECT attendee_user_id FROM meeting_time_negotiation_votes
            WHERE negotiation_id=%s AND slot_id=%s AND vote='yes'""",(negotiation_id,response['slot_id'])).fetchall()
        yes_ids = {v['attendee_user_id'] for v in votes} | {candidate['proposed_by_user_id']}
        if required and {p['attendee_user_id'] for p in required} <= yes_ids:
            selected = {k:candidate[k] for k in ('slot_id','start_time','end_time','timezone')}
            conn.execute("""UPDATE meeting_time_negotiations SET status='consented',
                selected_slot_json=%s,completed_at=%s,terminal_at=%s,terminal_authority='core:meeting',
                terminal_reason='all required participants consented',terminal_event_revision_id=event_revision_id,
                updated_at=%s WHERE negotiation_id=%s""",(_json(selected),now,now,now,negotiation_id))
            self._record_negotiation_event(conn,negotiation_id=negotiation_id,event_type='STATE_TRANSITIONED',
                actor_type='system',actor_id='core:meeting',prior_state='collecting_votes',
                next_state='consented',payload=dict(slot_id=response['slot_id']))

    def cancel_core_meeting(self, conn, *, negotiation_id, actor_id):
        """Domain cancellation, joined to the core delivery revocation."""
        if not hosted.is_postgres(conn) or not hosted.in_transaction(conn):
            raise ValueError('joined PG meeting cancellation required')
        now = utc_now_iso()
        changed = conn.execute("""UPDATE meeting_time_negotiations SET status='cancelled',
            terminal_authority=%s,terminal_at=%s,terminal_reason='meeting cancelled',
            terminal_event_revision_id=event_revision_id,completed_at=%s,updated_at=%s
            WHERE negotiation_id=%s AND status NOT IN ('consented','requester_decided','cancelled','expired','failed')""",
            ('user:'+actor_id,now,now,now,negotiation_id))
        if changed.rowcount != 1:
            raise ValueError('meeting cancellation state changed')
        self._record_negotiation_event(conn,negotiation_id=negotiation_id,event_type='STATE_TRANSITIONED',
            actor_type='user',actor_id=actor_id,next_state='cancelled',payload={})

    def cancel_core_clarification(self, conn, *, negotiation_id, actor_id):
        """Join cancellation to core binding revocation; retain prior effect receipts."""
        if not hosted.is_postgres(conn) or not hosted.in_transaction(conn):
            raise ValueError("joined PG cancellation required")
        changed = conn.execute(
            "UPDATE meeting_time_negotiations SET status='cancelled',terminal_authority=%s,terminal_at=%s,terminal_reason='core clarification cancelled',completed_at=%s,updated_at=%s WHERE negotiation_id=%s AND status='pending_decliner_input'",
            (
                "user:" + actor_id,
                utc_now_iso(),
                utc_now_iso(),
                utc_now_iso(),
                negotiation_id,
            ),
        )
        if changed.rowcount != 1:
            raise ValueError("meeting cancellation state changed")
        self._record_negotiation_event(
            conn,
            negotiation_id=negotiation_id,
            event_type="STATE_TRANSITIONED",
            actor_type="user",
            actor_id=actor_id,
            prior_state="pending_decliner_input",
            next_state="cancelled",
            payload={"reason": "core clarification cancelled"},
        )
