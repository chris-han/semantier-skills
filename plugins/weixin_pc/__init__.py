"""Register the Weixin PC skill and tools with Hermes."""

from pathlib import Path

from .tools import TOOLS, handler_for


def register(ctx):
    ctx.register_skill(
        name="weixin-pc",
        path=Path(__file__).with_name("SKILL.md"),
        description="Work on assigned personal WeChat jobs through the Weixin PC connector.",
    )
    for operation, (description, fields) in TOOLS.items():
        ctx.register_tool(
            name=f"weixin_pc_{operation}",
            toolset="weixin_pc",
            description=description,
            schema={"parameters": {
                "type": "object",
                "properties": {
                    key: {"type": "string", "minLength": 1, "maxLength": limit}
                    for key, limit in fields.items()
                },
                "required": list(fields),
                "additionalProperties": False,
            }},
            handler=handler_for(operation, fields),
        )
