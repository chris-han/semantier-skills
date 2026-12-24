"""Native optional Next-Prompt hook adapted from soymarketing v0.3.0 (MIT)."""
from pathlib import Path
import logging
import os

from agent.memory_provider import spawn_context_thread

_log = logging.getLogger(__name__)


def _eligible_native_platform(platform):
    # Canonical desktop gateway turns use Platform.LOCAL, not the UI's
    # historical "desktop" transcript source. The signed hosted post-commit
    # adapter owns scoped cloud generation; do not invoke its native hook too.
    return platform in {"local","desktop","tui"} and not (
        os.environ.get("HERMES_STATE_BACKEND","").lower()=="postgresql"
        or os.environ.get("SEMANTIER_STORAGE_BACKEND","").lower()=="postgresql"
        or os.environ.get("SEMANTIER_HOSTED_CORE_EXECUTION")=="1"
    )


def register(ctx):
    from agents.context_aware_next_prompt import (
        claim, finish, enabled, local_rows, _current_pair, _key, model_messages,
    )
    from services.context_aware_next_prompt import bounded_dialogue, parse_suggestion
    from hermes_constants import get_hermes_home

    home = Path(get_hermes_home()).resolve()
    task = "context_aware_next_prompt"
    ctx.register_auxiliary_task(task, display_name="Context-aware Next Prompt",
        description="One optional editable next-prompt recommendation")
    unloaded = False

    def generate(session_id, expected_user, expected_assistant, expected_row, dialogue):
        if unloaded or not enabled(home):
            return
        from time import sleep
        pair = None
        for _ in range(5):
            pair = _current_pair(local_rows(home,session_id))
            if pair and str(pair[0].get("id")) == str(expected_row):
                break
            sleep(0.1)
        if not pair or str(pair[0].get("id")) != str(expected_row) or pair[0]["content"] != expected_user or pair[1]["content"] != expected_assistant:
            return
        generation = claim(home, session_id, pair[1])
        if generation is None:
            return
        try:
            result = ctx.llm.complete(messages=model_messages(dialogue), task=task,
                purpose="next-prompt suggestion", max_tokens=120, temperature=0.2)
            text = parse_suggestion(getattr(result, "text", None))
            current = _current_pair(local_rows(home, session_id))
            if not unloaded and enabled(home) and current and _key(session_id,current[1]) == generation:
                finish(home, generation, text, basis={"kind":"recent"})
        except Exception as exc:
            _log.info("Next-Prompt unavailable category=%s",type(exc).__name__)
            finish(home,generation,None)

    def post(**kwargs):
        if unloaded or kwargs.get("completed_success") is not True or not _eligible_native_platform(kwargs.get("platform")):
            return
        author = kwargs.get("turn_author") or {}
        if author.get("is_bot") or str(author.get("id","")).startswith("bot:"):
            return
        session = kwargs.get("session_id")
        current = kwargs.get("user_message")
        answer = kwargs.get("assistant_response")
        history = kwargs.get("conversation_history") or []
        dialogue = bounded_dialogue(history,answer,current)
        raw = next((m for m in reversed(history[-20:]) if m.get("role") == "user"),None)
        row_id = (raw or {}).get("_row_id") or (raw or {}).get("id")
        if not session or dialogue is None:
            return
        if not row_id:
            # The native turn lease is still held at post_llm_call. Read only
            # the exact latest durable user boundary; never invent a row ID.
            from services.context_aware_next_prompt import is_machine_row
            current_row = next((item for item in reversed(local_rows(home, session))
                                if item.get("role") == "user"),None)
            if not current_row or is_machine_row(current_row) or current_row.get("content") != current:
                return
            row_id = current_row.get("id")
        if not row_id:
            return
        # Native persistence is authoritative: no caller language/role-only inference.
        spawn_context_thread(generate,name="context-aware-next-prompt",
          args=(session,current,answer,row_id,dialogue)).start()

    def dispose():
        nonlocal unloaded
        unloaded = True

    ctx.register_hook("post_llm_call", post)
    ctx.on_unload(dispose)
