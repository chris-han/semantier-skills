from pathlib import Path

from .tools import skillopt_sleep_optimize


def register(ctx):
    ctx.register_tool(
        name="skillopt_sleep_optimize",
        toolset="skillopt-sleep",
        handler=skillopt_sleep_optimize,
        description=(
            "Run one bounded pinned Microsoft SkillOpt-Sleep comparison for a selected skill and "
            "route an accepted procedural candidate to native pending review."
        ),
        schema={
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "skill_name": {"type": "string"},
                    "skill_path": {"type": "string"},
                    "tasks_file": {"type": "string"},
                    "mode": {
                        "type": "string",
                        "enum": ["closed_semantic", "open_discovery"],
                        "default": "closed_semantic",
                    },
                    "model": {"type": "string"},
                    "max_tasks": {"type": "integer", "minimum": 2, "maximum": 20, "default": 6},
                    "request_id": {"type": "string"},
                },
                "required": ["skill_name", "skill_path", "tasks_file", "request_id"],
            }
        },
    )
    ctx.register_skill(
        name="skillopt_sleep",
        path=Path(__file__).parent / "SKILL.md",
        description="Bounded pinned SkillOpt-Sleep optimization for one selected procedural skill.",
    )

