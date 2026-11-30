"""Hermes wrappers around the trusted Semantier task connector."""

import json
import os
import socket

TOOLS = {
    "connect": ("Check or request the Weixin connection for the assigned task.", {}),
    "peer_lookup": ("Look up a saved direct peer eligible for this task.", {"name": 200}),
    "read": ("Read approved deliveries and recent retained replies for this Weixin task.", {}),
    "record_meeting_reply": ("Retain the interpretation of the exact quoted meeting reply as peer evidence. Interpretation is JSON with intent accept, decline, clarification or unavailable. For counterproposal also supply slot with start_time, end_time and timezone, location, and tentative (boolean).", {"effect_ref": 39, "message_id": 256, "interpretation": 2048}),
    "prepare_meeting": ("Prepare the initial meeting offer for the owner. Provide the meeting purpose, location, and slot as JSON with start_time, end_time and timezone.", {"title": 240, "location": 240, "slot": 512}),
    "prepare_text": ("Prepare exact text for owner review and deliver it after approval while this run is active.", {"round": 2, "text": 4096}),
    "prepare_file": ("Prepare a published FileX file for owner review and deliver it after approval while this run is active.", {"round": 2, "path": 512}),
    "send_text": ("Dispatch an approved text effect for the task's bound peer.", {"effect_ref": 39}),
    "send_file": ("Dispatch an approved published artifact effect.", {"effect_ref": 39}),
    "reconcile": ("Read the outcome of an existing task effect.", {"effect_ref": 256}),
}


def _managed_call(operation, args):
    try:
        from hermes_constants import get_hermes_home

        directory = os.open(get_hermes_home(), os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
                # Connect includes the daemon startup and the owner's native QR window.
                peer.settimeout(385 if operation == "connect" else 115)
                peer.connect(f"/proc/self/fd/{directory}/.weixin-connect.sock")
                peer.sendall(json.dumps([operation, args], ensure_ascii=False).encode() + b"\n")
                with peer.makefile("rb") as reader:
                    line = reader.readline(24577)
                if len(line) > 24576 or not line.endswith(b"\n"):
                    raise ValueError("Invalid connector response")
                return json.loads(line)
        finally:
            os.close(directory)
    except (OSError, ValueError):
        return {"ok": False, "error": "connector_unavailable"}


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
        if operation in TOOLS and os.environ.get("SEMANTIER_MANAGED_WEIXIN_CONNECT") == "1":
            return json.dumps(_managed_call(operation, args), ensure_ascii=False)
        try:
            from agents.weixin_pc_tool_scope import dispatch
        except ImportError:
            return json.dumps({"ok": False, "error": "connector_unavailable"})
        return json.dumps(dispatch(operation, args), ensure_ascii=False)

    return handle
