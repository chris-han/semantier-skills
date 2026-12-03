from pathlib import Path
from .catalog import catalog_cli, inspect_catalog
from .datasets import dataset_cli, manage_dataset, setup_legacy_cli
from .schemas import TOOL_SCHEMAS
from .tools import prepare_trial, inspect_artifact


def register(ctx):
    ctx.register_cli_command(name="skeef", help="Discover SKEEF benchmarks and replay supported evidence",
                             setup_fn=catalog_cli.setup, handler_fn=catalog_cli.run)
    # Historical command identity remains a narrow alias over the same implementation.
    ctx.register_cli_command(name="skfef", help="Legacy SKFEF Tender dataset command",
                             setup_fn=setup_legacy_cli, handler_fn=dataset_cli)
    description, parameters = TOOL_SCHEMAS["skeef_catalog"]
    ctx.register_tool(name="skeef_catalog", toolset="skeef", description=description,
                      schema={"parameters": parameters}, handler=inspect_catalog)
    description, parameters = TOOL_SCHEMAS["skeef_dataset"]
    ctx.register_tool(name="skeef_dataset", toolset="skeef", description=description,
                      schema={"parameters": parameters}, handler=manage_dataset)
    description, parameters = TOOL_SCHEMAS["skeef_prepare_trial"]
    ctx.register_tool(name="skeef_prepare_trial", toolset="skeef", description=description,
                      schema={"parameters": parameters}, handler=prepare_trial)
    description, parameters = TOOL_SCHEMAS["skeef_inspect_artifact"]
    ctx.register_tool(name="skeef_inspect_artifact", toolset="skeef", description=description,
                      schema={"parameters": parameters}, handler=inspect_artifact)
    # Historical tool identities are aliases over the same handlers and data root.
    description, parameters = TOOL_SCHEMAS["skfef_dataset"]
    ctx.register_tool(name="skfef_dataset", toolset="skeef", description=description,
                      schema={"parameters": parameters}, handler=manage_dataset)
    description, parameters = TOOL_SCHEMAS["skfef_prepare_trial"]
    ctx.register_tool(name="skfef_prepare_trial", toolset="skeef", description=description,
                      schema={"parameters": parameters}, handler=prepare_trial)
    description, parameters = TOOL_SCHEMAS["skfef_inspect_artifact"]
    ctx.register_tool(name="skfef_inspect_artifact", toolset="skeef", description=description,
                      schema={"parameters": parameters}, handler=inspect_artifact)
    ctx.register_skill(name="skeef", path=Path(__file__).with_name("SKILL.md"),
                       description="Knowledge Engineering evaluation discovery and retained-evidence replay.")
