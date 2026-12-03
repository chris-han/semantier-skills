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
    "skeef_catalog": (
        "Discover the SKEEF benchmark portfolio or inspect one exact entry. Reference-only studies "
        "are evidence pointers, not runnable suites.",
        {"type": "object", "properties": {
            "action": {"enum": ["list", "show"]},
            "id": {"type": "string"},
            "group": {"enum": ["tender-law", "skillflow", "workflow-rsi", "action-knowledge"]},
        }, "required": ["action"], "additionalProperties": False},
    ),
    "skeef_dataset": (
        "List immutable dataset packages, install exact retained bytes, or replay supported historical "
        "assessments offline without model inference.",
        {"type": "object", "properties": {
            "action": {"enum": ["list", "install", "replay"]},
            "id": {"type": "string"}, "version": {"type": "string"},
            "archive_path": {"type": "string", "description": "Local ZIP downloaded from its catalog source."},
        }, "required": ["action"], "additionalProperties": False},
    ),
    "skeef_prepare_trial": (
        "Render the frozen historical Tender v1 source-only S0 prompt. This is deterministic preparation, not execution.",
        {"type": "object", "properties": {"trial": TRIAL},
         "required": ["trial"], "additionalProperties": False},
    ),
    "skeef_inspect_artifact": (
        "Fingerprint retained assistant text and optionally validate verifier-visible output custody. "
        "This does not semantically score the artifact.",
        {"type": "object", "properties": {
            "candidate_text": {"type": "string"},
            "output_custody": {"type": "object", "properties": {
                "verifier_visible": {"type": "boolean"},
                "expected_sha256": {"type": "string"},
                "observed_sha256": {"type": "string"},
            }, "required": ["verifier_visible", "expected_sha256", "observed_sha256"],
               "additionalProperties": False},
        }, "required": ["candidate_text"], "additionalProperties": False},
    ),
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
        {"type": "object", "properties": {
            "candidate_text": {"type": "string"},
            "output_custody": {"type": "object", "properties": {
                "verifier_visible": {"type": "boolean"},
                "expected_sha256": {"type": "string"},
                "observed_sha256": {"type": "string"},
            }, "required": ["verifier_visible", "expected_sha256", "observed_sha256"],
               "additionalProperties": False},
        }, "required": ["candidate_text"], "additionalProperties": False},
    ),
}
