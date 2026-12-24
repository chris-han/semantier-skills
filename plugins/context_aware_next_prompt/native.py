"""Single package-owned native advisory core shared by Desktop and hosted Runtime.

No Semantier Runtime import, graph service, provider credential, or model
authority is required by the native plugin. The hosts supply their own
already-authorized session and package enablement checks.
"""
from __future__ import annotations
from contextlib import closing, contextmanager
from hashlib import sha256
import json
from pathlib import Path
from time import time
import unicodedata

PLUGIN_ID = "context_aware_next_prompt"
TTL = 300
MAX_TURN_CHARS = 800
MAX_DIALOGUE_CHARS = 4000
MAX_SUGGESTION_CHARS = 160

# Persisted native machine-origin markers, not language-dependent text patterns.
_MACHINE_KEYS = (
    "author_bot_id", "internal_result_hash", "coordination_receipt",
    "machine_origin", "agent_origin", "is_bot", "author_is_bot",
)


def is_machine_row(row: dict) -> bool:
    metadata = row.get("display_metadata") or row.get("metadata") or {}
    authors = (row.get("author"), metadata.get("author") if isinstance(metadata, dict) else None)
    return (
        any(row.get(key) for key in _MACHINE_KEYS)
        or isinstance(metadata, dict) and any(metadata.get(key) for key in _MACHINE_KEYS)
        or any(isinstance(author, dict) and (author.get("is_bot")
            or str(author.get("id", "")).startswith("bot:")) for author in authors)
    )


def _human(row: dict) -> str | None:
    from agent.context_compressor import user_originated_turn_view
    if is_machine_row(row):
        return None
    projected = user_originated_turn_view(row)
    content = projected.get("content") if projected else None
    if not isinstance(content, str) or not content.strip() or content.lstrip().startswith("/"):
        return None
    return content


def bounded_dialogue(rows, final_assistant: str, current_user: str):
    """Latest raw user row must be the current foreground human; no lookback substitution."""
    if not isinstance(final_assistant, str) or not final_assistant.strip():
        return None
    recent = tuple(rows[-20:])
    idx = next((i for i in range(len(recent) - 1, -1, -1)
                if recent[i].get("role") == "user"), None)
    if idx is None or _human(recent[idx]) != current_user:
        return None
    out = [{"role": "user", "content": current_user[:MAX_TURN_CHARS]},
           {"role": "assistant", "content": final_assistant[:MAX_TURN_CHARS]}]
    prior = []
    for row in recent[:idx]:
        role = row.get("role")
        if role == "user":
            text = _human(row)
            if text is None:
                # Machine-triggered responses aren't part of human dialogue either.
                prior.append(None)
                continue
            prior.append({"role": role, "content": text[:MAX_TURN_CHARS]})
        elif role == "assistant" and not row.get("tool_calls") and not row.get("display_kind") and not is_machine_row(row):
            text = row.get("content")
            if prior and prior[-1] is not None and prior[-1]["role"] == "user" and isinstance(text, str) and text.strip():
                prior.append({"role": role, "content": text[:MAX_TURN_CHARS]})
    # Include at most two complete preceding human/assistant pairs.
    pairs = []
    for left, right in zip(prior, prior[1:]):
        if left and right and left["role"] == "user" and right["role"] == "assistant":
            pairs.append([left, right])
    for pair in reversed(pairs[-2:]):
        if sum(len(item["content"]) for item in out + pair) > MAX_DIALOGUE_CHARS:
            break
        out = pair + out
    return out


def parse_suggestion(raw):
    """Accept only one plain draft suggestion, never a command or action."""
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > 4096:
        return None
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(value, dict) or set(value) != {"text", "kind"}:
        return None
    text, kind = value["text"], value["kind"]
    if kind not in ("continue", "clarify", "evaluate", "explore") or not isinstance(text, str):
        return None
    if any(unicodedata.category(char) in ("Cc", "Cs") for char in text):
        return None
    text = text.strip()
    if not text or len(text) > MAX_SUGGESTION_CHARS or text.startswith("/") or "`" in text:
        return None
    return {"text": text, "kind": kind}


def classify_completion(payload):
    """Return a safe diagnostic and a draft only for a complete valid response.

    Never retain model reasoning, rejected content, or arbitrary finish strings.
    """
    choices = payload.get("choices") if isinstance(payload, dict) else None
    choice = choices[0] if isinstance(choices, list) and len(choices) == 1 else {}
    choice = choice if isinstance(choice, dict) else {}
    message = choice.get("message")
    message = message if isinstance(message, dict) else {}
    reason = choice.get("finish_reason")
    allowed = {"stop", "length", "content_filter", "tool_calls", "function_call"}
    finish_reason = reason if isinstance(reason, str) and reason in allowed else "unknown"
    raw = message.get("content")
    result = {"finish_reason":finish_reason,
              "content_chars":len(raw) if isinstance(raw, str) else 0,
              "reasoning_present":bool(message.get("reasoning_content") or message.get("reasoning"))}
    suggestion = None
    if finish_reason != "stop" or message.get("tool_calls"):
        result["category"] = "incomplete_or_ineligible"
    elif not isinstance(raw, str) or not raw.strip():
        result["category"] = "empty"
    else:
        suggestion = parse_suggestion(raw)
        if suggestion:
            result["category"] = "ready"
        else:
            try:
                value = json.loads(raw)
            except (ValueError, TypeError):
                value = None
            result["category"] = "explicit_abstention" if value == {"text":"","kind":"abstain"} else "invalid_output"
    return suggestion, result


@contextmanager
def profile_state(home: Path):
    from hermes_constants import reset_hermes_home_override, set_hermes_home_override
    from hermes_cli.plugins_state import PluginState
    previous = set_hermes_home_override(str(home.resolve()))
    try:
        yield PluginState(PLUGIN_ID)
    finally:
        reset_hermes_home_override(previous)


def native_enabled(home):
    """Native package admission is the authority; recheck exact profile opt-in."""
    from hermes_constants import reset_hermes_home_override, set_hermes_home_override
    from hermes_cli.config import read_user_config_raw
    import hermes_yaml as yaml
    previous = set_hermes_home_override(str(home.resolve()))
    try:
        config = read_user_config_raw()
        plugins = config.get("plugins") or {}
        if PLUGIN_ID not in (plugins.get("enabled") or ()) or PLUGIN_ID in (plugins.get("disabled") or ()):
            return False
        installed=home/"plugins"/PLUGIN_ID
        if installed.is_symlink() or not installed.is_dir():
            return False
        # This code is loaded from the actual native-installed package. The
        # native PM owns package admission; the manifest binds its renderer.
        manifest=installed/"plugin.yaml"
        renderer=installed/"desktop/plugin.js"
        if manifest.is_symlink() or renderer.is_symlink():
            return False
        value=yaml.safe_load(manifest.read_text())
        return (value.get("name")==PLUGIN_ID and sha256(renderer.read_bytes()).hexdigest()
                ==value.get("renderer_module",{}).get("sha256"))
    except (OSError,ValueError,AttributeError,yaml.YAMLError):
        return False
    finally:
        reset_hermes_home_override(previous)


def _digest(value) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":")).encode()).hexdigest()


def _key(session_id, row):
    return "turn:" + _digest([session_id, str(row["id"]), row.get("message_uid"), _digest(row["content"])])


def _current_pair(rows):
    """Exact latest native human/assistant boundary, not preceding human fallback."""
    if not rows or rows[-1].get("role") != "assistant" or rows[-1].get("tool_calls"):
        return None
    a = rows[-1]
    if is_machine_row(a) or a.get("display_kind") or not isinstance(a.get("content"), str) or not a.get("id"):
        return None
    user = next((row for row in reversed(rows[:-1]) if row.get("role") == "user"), None)
    if user is None or not isinstance(user.get("content"), str):
        return None
    dialogue = bounded_dialogue(rows, a["content"], user["content"])
    return (user, a, dialogue) if dialogue else None


def validate_request(body):
    import re
    if not isinstance(body, dict) or body.get("operation") not in {"read","dismiss"}:
        raise ValueError("Invalid operation")
    dismiss = body.get("generation") if body["operation"] == "dismiss" else None
    if set(body) != ({"operation","session_id","generation"} if dismiss is not None else {"operation","session_id"}):
        raise ValueError("Invalid request shape")
    session = body["session_id"]
    if not isinstance(session,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}",session):
        raise ValueError("Invalid session")
    if body["operation"] == "dismiss" and (not isinstance(dismiss,str) or not re.fullmatch(r"turn:[a-f0-9]{64}",dismiss)):
        raise ValueError("Invalid generation")
    return session,dismiss


def local_rows(home,session_id):
    from hermes_state import SessionDB
    with profile_state(home), closing(SessionDB(read_only=True)) as db:
        conversation=db.get_session(session_id)
        if not conversation or conversation.get("ended_at") is not None:
            raise PermissionError("Current profile conversation required")
        return db.get_messages(session_id,limit=20,latest=True)


def _session_key(session_id):
    return _digest(session_id)


def claim(home, session_id, row, *, now=None):
    generation = _key(session_id, row)
    key = _session_key(session_id)
    timestamp = time() if now is None else now
    claimed = False

    def update(old):
        nonlocal claimed
        records = dict(old or {})
        current = records.get(key)
        if current and current.get("generation") == generation:
            return records
        # Bound persistent native plugin data. Never retain dialogue/evidence excerpts.
        records.pop(key,None)
        records = dict(sorted(records.items(), key=lambda item:item[1]["timestamp"],reverse=True)[:63])
        records[key] = {"generation":generation,"status":"pending","timestamp":timestamp}
        claimed = True
        return records
    with profile_state(home) as state:
        state.update("turns",update,{})
    return generation if claimed else None


def finish(home, generation, suggestion, *, basis=None, now=None):
    def update(old):
        records = dict(old or {})
        for key, record in records.items():
            if record.get("generation") == generation and record.get("status") == "pending":
                records[key] = {"generation":generation,"status":"ready" if suggestion else "abstained",
                                "timestamp":time() if now is None else now,
                                **({"suggestion": suggestion, "basis":basis} if suggestion else {})}
                break
        return records
    with profile_state(home) as state:
        state.update("turns",update,{})


def read_or_dismiss(home, session_id, rows, *, dismiss=None, now=None, enabled_check=None):
    pair = _current_pair(rows)
    if not pair or not (enabled_check or native_enabled)(home):
        return None
    generation = _key(session_id, pair[1])
    key = _session_key(session_id)
    with profile_state(home) as state:
        if dismiss is not None:
            def update(old):
                records = dict(old or {})
                record = records.get(key)
                if dismiss == generation and record and record.get("generation") == generation:
                    records[key] = {"generation":generation,"status":"dismissed","timestamp":time()}
                return records
            state.update("turns",update,{})
            return None
        record = state.get("turns",{}).get(key)
    if (not record or record.get("generation") != generation or record.get("status") != "ready"
            or (time() if now is None else now) - record["timestamp"] > TTL):
        return None
    return {"id":generation, **record["suggestion"], "basis":record.get("basis")}


def model_messages(dialogue, graph=None):
    policy = Path(__file__).with_name("prompt.md").read_text(encoding="utf-8")
    payload={"dialogue":dialogue,"related_project_evidence":graph}
    return [{"role":"system","content":policy},
            {"role":"user","content":json.dumps(payload,ensure_ascii=False,separators=(",",":"))}]
