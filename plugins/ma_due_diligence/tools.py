"""Read-side entry point for the active Hermes user."""

import json

SCHEMA = {
    "name": "compare_acquisition_targets",
    "description": "Compare public acquisition candidates or read a saved hypothetical diligence memo by its exact pin.",
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "terms": {
                "type": "object",
                "additionalProperties": {"type": "string"},
                "description": "Optional scenario overrides. Omit to list choices. Examples include thesis, search, region, votes, price and date.",
            },
            "pin": {"type": "string", "description": "Exact saved investment memo pin in this Workspace."},
        },
    },
}


def compare_acquisition_targets(args, **_kwargs):
    from agents.governed_tool_context import resolve_authenticated_tool_context

    context = resolve_authenticated_tool_context()
    if context is None:
        return json.dumps({"ok": False, "error": "AUTHENTICATED_WORKSPACE_REQUIRED"})
    from agents.ma_due_diligence_api import compare_in_chat

    try:
        result = compare_in_chat(context, args)
    except PermissionError:
        return json.dumps({"ok": False, "error": "FORBIDDEN"})
    except (KeyError, ValueError, FileNotFoundError):
        return json.dumps({"ok": False, "error": "CHECK_SCENARIO_OR_MEMO"})
    return json.dumps({"ok": True, "result": result}, ensure_ascii=False)
