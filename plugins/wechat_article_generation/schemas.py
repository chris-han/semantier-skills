"""Schemas for native browser readiness and evidence completeness."""
OBSERVATION = {
    "type": "object",
    "properties": {
        "article_id": {"type": "string"},
        "account": {"type": "string"},
        "source_ref": {"type": "string"},
        "published_at": {"type": "string"},
        "observed_at": {"type": "string"},
        "window_hours": {"type": "number"},
        "read_metric": {"enum": ["read_users", "read_views"]},
        "reads": {"type": "integer", "minimum": 0},
        "exact": {"type": "boolean"},
        "article_type": {"type": "string"},
        "position": {"type": "string"},
    },
    "additionalProperties": False,
}
OBSERVATION["required"] = list(OBSERVATION["properties"])
COMPLETION = {
    "type": "object",
    "properties": {
        "rate": {"type": "number", "minimum": 0, "maximum": 1},
        "source_ref": {"type": "string"},
        "definition": {"type": "string"},
        "observed_at": {"type": "string"},
        "window_hours": {"type": "number"},
        "measurement": {"enum": ["platform_observed", "authorized_measured"]},
    },
    "required": ["rate", "source_ref", "definition", "observed_at", "window_hours", "measurement"],
    "additionalProperties": False,
}
TOOL_SCHEMAS = {
    "wechat_article_browser_status": (
        "Check whether the current desktop turn holds a visible preview guest binding. Confirm the WeChat page and login separately.",
        {"type": "object", "properties": {}, "additionalProperties": False},
    ),
    "wechat_article_evidence_check": (
        "Validate supplied observation completeness and calculate comparable relative readership. Does not independently verify the observations or certify format effectiveness.",
        {"type": "object", "properties": {
            "article": OBSERVATION,
            "completion": COMPLETION,
            "baseline": {"type": "array", "items": OBSERVATION},
        }, "required": ["article", "baseline"], "additionalProperties": False},
    ),
}
