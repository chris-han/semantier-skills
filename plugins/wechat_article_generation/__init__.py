from pathlib import Path
from .schemas import TOOL_SCHEMAS
from .tools import browser_status, evidence_check


def register(ctx):
    for name, handler in (
        ("wechat_article_browser_status", browser_status),
        ("wechat_article_evidence_check", evidence_check),
    ):
        description, parameters = TOOL_SCHEMAS[name]
        ctx.register_tool(name=name, toolset="wechat_article_generation",
                          description=description, schema={"parameters": parameters},
                          handler=handler)
    ctx.register_skill(name="wechat_article_generation",
                       path=Path(__file__).with_name("SKILL.md"),
                       description="Evidence-grounded WeChat article discovery and generation.")
