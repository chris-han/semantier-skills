"""Hermes wrappers around the trusted Semantier task connector."""

import json

TOOLS = {
    "connect": ("Check or request the Weixin connection for the assigned task.", {}),
    "peer_lookup": ("Look up a saved direct peer eligible for this task.", {"name": 200}),
    "read": ("Read updates for the task's bound Weixin conversation.", {}),
    "send_text": ("Submit a text effect for the task's bound peer.", {"text": 16384}),
    "send_file": ("Submit delivery of an approved published artifact.", {"artifact_ref": 256}),
    "reconcile": ("Read the outcome of an existing task effect.", {"effect_ref": 256}),
}


def handler_for(operation, fields):
    def handle(args, **_):
        if (
            not isinstance(args, dict)
            or args.keys() != fields.keys()
            or any(
                not isinstance(value, str) or not value.strip() or len(value) > fields[key]
                for key, value in args.items()
            )
        ):
            return json.dumps({"ok": False, "error": "invalid_arguments"})
        try:
            from agents.weixin_pc_tool_scope import dispatch
        except ImportError:
            return json.dumps({"ok": False, "error": "connector_unavailable"})
        return json.dumps(dispatch(operation, args), ensure_ascii=False)

    return handle
