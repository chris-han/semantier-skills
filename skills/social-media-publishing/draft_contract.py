"""Narrow draft-only checks; never a credential, authority, or receipt store.

Inputs must be constructed by the existing signed session, artifact and
browser-target owners from real observations. These pure checks do not
authenticate caller-supplied JSON, resolve paths, launch browsers, or click.
Only the existing effect owner may atomically reserve a write and carry it out.
"""
from dataclasses import dataclass
from enum import Enum
import hashlib
import unicodedata


@dataclass(frozen=True)
class Artifact:
    project_ref: str
    artifact_ref: str
    revision: int
    content_sha256: str
    byte_length: int


@dataclass(frozen=True)
class BrowserTarget:
    session_ref: str
    guest_ref: str
    lease_ref: str
    origin: str
    account_ref: str
    page_generation: str


@dataclass(frozen=True)
class Intent:
    request_ref: str
    target: BrowserTarget
    artifact: Artifact
    effect: str


class Status(str, Enum):
    PREFILLED = "PREFILLED"
    SAVE_UNKNOWN = "SAVE_UNKNOWN"
    DRAFT_SAVED_VERIFIED = "DRAFT_SAVED_VERIFIED"
    AWAITING_USER_PUBLICATION = "AWAITING_USER_PUBLICATION"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class Receipt:
    intent: Intent
    status: Status


class Action(str, Enum):
    # These are proposals to the existing effect owner, not authorization.
    VERIFY_IMPORT = "VERIFY_IMPORT"
    IMPORT = "IMPORT"
    RESERVE_SAVE = "RESERVE_SAVE"
    READBACK = "READBACK"
    BLOCKED = "BLOCKED"


def check_import(intent: Intent, owner_grant: Intent | None, artifact: Artifact,
                 current_target: BrowserTarget, content: bytes) -> Action:
    """Validate exactly the pinned Word bytes and selected native WeChat guest.

    Call after scope authorization and before any file chooser operation. The
    native artifact owner must attest DOCX media type, permitted file-input
    ref and signed target. No generic upload/file path is accepted.
    """
    if owner_grant is None or intent != owner_grant or intent.effect != "draft_only":
        return Action.BLOCKED
    if not all((intent.request_ref, artifact.project_ref, artifact.artifact_ref,
                current_target.session_ref, current_target.guest_ref, current_target.lease_ref,
                current_target.account_ref, current_target.page_generation)):
        return Action.BLOCKED
    if artifact != intent.artifact or current_target != intent.target:
        return Action.BLOCKED
    if current_target.origin != "https://mp.weixin.qq.com" or artifact.revision < 0:
        return Action.BLOCKED
    if artifact.byte_length <= 0 or len(content) != artifact.byte_length:
        return Action.BLOCKED
    if hashlib.sha256(content).hexdigest() != artifact.content_sha256:
        return Action.BLOCKED
    return Action.IMPORT


def choose_action(intent: Intent, prior: Receipt | None, *,
                  preview_verified: bool, native_draft_control: bool) -> Action:
    """Choose the next safe proposal from existing owner receipt state.

    On RESERVE_SAVE the existing owner must atomically transition the
    prefilled receipt to SAVE_UNKNOWN (same intent); only the holder of
    the successful reservation may click once. Uncertain or completed
    requests reconcile/read back, never click again. Retrying must have
    new verified evidence and explicit owner resolution, not a fresh
    request ID chosen by the model.
    """
    if intent.effect != "draft_only":
        return Action.BLOCKED
    if prior is None:
        return Action.VERIFY_IMPORT
    if prior.intent != intent:
        return Action.BLOCKED
    if prior.status in (Status.SAVE_UNKNOWN, Status.DRAFT_SAVED_VERIFIED,
                        Status.AWAITING_USER_PUBLICATION):
        return Action.READBACK
    if prior.status == Status.PREFILLED and preview_verified and native_draft_control:
        return Action.RESERVE_SAVE
    return Action.BLOCKED


@dataclass(frozen=True)
class Witness:
    title: str
    body: tuple[str, ...]
    headers: tuple[str, ...]
    tables: tuple[tuple[str, ...], ...]
    images: tuple[str, ...]


def _normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def verify_readback(expected: Witness, observed: Witness, *, draft_identity: str,
                    account_matches: bool, reopened_from_list: bool) -> bool:
    """Compare full ordered visible content, after independent native reopen.

    Image IDs here are independently observed visual-content witnesses, not
    uploaded source byte hashes or URLs (a platform can re-encode images).
    The existing owner must bind the nonempty draft_identity to the same
    account, request and final server-backed listing before using this result.
    """
    if not draft_identity.strip() or not account_matches or not reopened_from_list:
        return False
    def normalized(w: Witness) -> Witness:
        return Witness(
            _normalize(w.title), tuple(_normalize(x) for x in w.body),
            tuple(_normalize(x) for x in w.headers),
            tuple(tuple(_normalize(x) for x in row) for row in w.tables),
            w.images,
        )
    return bool(expected.title.strip() and expected.body and normalized(expected) == normalized(observed))
