"""Schemas for native browser readiness and evidence completeness."""
SOURCE = {
    "type": "object",
    "properties": {
        "provider": {"type": "string"},
        "series": {"type": "string", "description": "Stable source metric series or field identity."},
        "ref": {"type": "string", "description": "Redacted source locator for this row."},
    },
    "required": ["provider", "series", "ref"],
    "additionalProperties": False,
}
MEASUREMENT = {
    "measurement_start": {"type": "string", "description": "Inclusive ISO-8601 timestamp with timezone."},
    "measurement_end": {"type": "string", "description": "Exclusive ISO-8601 timestamp with timezone."},
    "collected_at": {"type": "string", "description": "When the source was actually observed, with timezone."},
    "source": SOURCE,
}
OBSERVATION = {
    "type": "object",
    "properties": {
        **MEASUREMENT,
        "article_id": {"type": "string"},
        "account": {"type": "string"},
        "published_at": {"type": "string"},
        "window_basis": {"enum": ["publication_elapsed", "publication_day", "calendar_range", "unknown"]},
        "read_metric": {"enum": ["read_users", "read_views"]},
        "metric_definition": {"type": "string"},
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
        **MEASUREMENT,
        "article_id": {"type": "string"},
        "rate": {"type": "number", "minimum": 0, "maximum": 1},
        "definition": {"type": "string"},
        "denominator_metric": {"enum": ["read_users", "read_views"]},
        "denominator_count": {"type": "integer", "minimum": 1},
        "measurement": {"enum": ["platform_observed", "authorized_measured"]},
    },
    "additionalProperties": False,
}
COMPLETION["required"] = [key for key in COMPLETION["properties"] if key != "denominator_count"]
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
