"""Register the Weixin PC skill and tools with Hermes."""

from pathlib import Path

from .tools import TOOLS, handler_for


def register(ctx):
    ctx.register_skill(
        name="weixin-pc",
        path=Path(__file__).with_name("SKILL.md"),
        description="Work on assigned personal WeChat jobs through the Weixin PC connector.",
    )
    ctx.register_tool(name="weixin_pc_connect", toolset="weixin_pc", **_tool_options("connect"))
    ctx.register_tool(name="weixin_pc_peer_lookup", toolset="weixin_pc", **_tool_options("peer_lookup"))
    ctx.register_tool(name="weixin_pc_read", toolset="weixin_pc", **_tool_options("read"))
    ctx.register_tool(name="weixin_pc_record_meeting_reply", toolset="weixin_pc", **_tool_options("record_meeting_reply"))
    ctx.register_tool(name="weixin_pc_prepare_meeting", toolset="weixin_pc", **_tool_options("prepare_meeting"))
    ctx.register_tool(name="weixin_pc_prepare_text", toolset="weixin_pc", **_tool_options("prepare_text"))
    ctx.register_tool(name="weixin_pc_prepare_file", toolset="weixin_pc", **_tool_options("prepare_file"))
    ctx.register_tool(name="weixin_pc_send_text", toolset="weixin_pc", **_tool_options("send_text"))
    ctx.register_tool(name="weixin_pc_send_file", toolset="weixin_pc", **_tool_options("send_file"))
    ctx.register_tool(name="weixin_pc_reconcile", toolset="weixin_pc", **_tool_options("reconcile"))


def _tool_options(operation):
    description, fields = TOOLS[operation]
    return {
        "description": description,
        "schema": {"parameters": {
            "type": "object",
            "properties": {
                key: {"type": "string", "minLength": 1, "maxLength": limit}
                for key, limit in fields.items()
            },
            "required": list(fields),
            "additionalProperties": False,
        }},
        "handler": handler_for(operation, fields),
    }
