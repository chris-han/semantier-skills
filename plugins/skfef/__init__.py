from pathlib import Path
from .schemas import TOOL_SCHEMAS
from .tools import prepare_trial, inspect_artifact


def register(ctx):
    for name, handler in (
        ("skfef_prepare_trial", prepare_trial),
        ("skfef_inspect_artifact", inspect_artifact),
    ):
        description, parameters = TOOL_SCHEMAS[name]
        ctx.register_tool(name=name, toolset="skfef", description=description,
                          schema={"parameters": parameters}, handler=handler)
    ctx.register_skill(name="skfef", path=Path(__file__).with_name("SKILL.md"),
                       description="Source-grounded knowledge formation evaluation.")
