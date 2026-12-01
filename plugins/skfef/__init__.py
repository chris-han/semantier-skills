from pathlib import Path
from .datasets import dataset_cli, manage_dataset, setup_cli
from .schemas import TOOL_SCHEMAS
from .tools import prepare_trial, inspect_artifact


def register(ctx):
    ctx.register_cli_command(name="skfef", help="Install and replay SKFEF datasets",
                             setup_fn=setup_cli, handler_fn=dataset_cli)
    for name, handler in (
        ("skfef_dataset", manage_dataset),
        ("skfef_prepare_trial", prepare_trial),
        ("skfef_inspect_artifact", inspect_artifact),
    ):
        description, parameters = TOOL_SCHEMAS[name]
        ctx.register_tool(name=name, toolset="skfef", description=description,
                          schema={"parameters": parameters}, handler=handler)
    ctx.register_skill(name="skfef", path=Path(__file__).with_name("SKILL.md"),
                       description="Source-grounded knowledge formation evaluation.")
