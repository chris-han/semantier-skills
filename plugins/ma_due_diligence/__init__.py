"""Native general plugin. The Semantier host binds signed development scope."""


def register(ctx):
    from .tools import SCHEMA, compare_acquisition_targets

    ctx.register_tool(
        name="compare_acquisition_targets",
        toolset="ma_due_diligence",
        schema=SCHEMA,
        handler=compare_acquisition_targets,
    )
