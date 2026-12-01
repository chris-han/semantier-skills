TRIAL = {
    "type": "object",
    "properties": {
        "trial_id": {"type": "string"},
        "track": {"type": "string"},
        "task": {"type": "string"},
        "source_spans": {
            "type": "array", "minItems": 1,
            "items": {
                "type": "object",
                "properties": {
                    "source_id": {"type": "string"},
                    "span_id": {"type": "string"},
                    "verbatim_text": {"type": "string"},
                },
                "required": ["source_id", "span_id", "verbatim_text"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["trial_id", "track", "task", "source_spans"],
    "additionalProperties": False,
}

TOOL_SCHEMAS = {
    "skfef_dataset": (
        "List benchmark datasets, install an exact version into the active profile, "
        "from its Feishu ZIP, or replay its retained judgments offline. This does not invoke a model.",
        {"type": "object", "properties": {
            "action": {"enum": ["list", "install", "replay"]},
            "id": {"type": "string"}, "version": {"type": "string"},
            "archive_path": {"type": "string", "description": "Local ZIP downloaded from the catalog Feishu link."},
        }, "required": ["action"], "additionalProperties": False},
    ),
    "skfef_prepare_trial": (
        "Render the frozen Tender v1 source-only S0 prompt from a candidate-visible trial. "
        "Use in the evaluation controller, not inside a measured candidate turn. Never supply references.",
        {"type": "object", "properties": {"trial": TRIAL},
         "required": ["trial"], "additionalProperties": False},
    ),
    "skfef_inspect_artifact": (
        "Fingerprint retained assistant text and identify empty or unresolved protocol envelopes. "
        "This is an artifact observation, not semantic scoring or proof of provider execution.",
        {"type": "object", "properties": {"candidate_text": {"type": "string"}},
         "required": ["candidate_text"], "additionalProperties": False},
    ),
}
