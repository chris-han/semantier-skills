"""Thin native plugin adapter. Scientific references and scorers stay in dlm-research."""
import hashlib
import json
import re


_CONTRACT = "skfef.tender.native-s0.prompt.v1"
_TRACKS = {"PRIMARY_FORMATION", "LCR_CONFLICT", "NO_EDIT"}
_TRAILER = (
    "For this DEVELOPMENT research task, form an advisory reusable knowledge candidate "
    "using the active Knowledge Formation skill. Use only the supplied task and source "
    "material. Do not retrieve external law, references, labels, answers, or other cases. "
    "Preserve exact source locators and quotations for material propositions; identify "
    "scope, conditions, exceptions, cross-references, and unresolved points where "
    "supported. Distinguish source statements from interpretation. Do not save, "
    "compile, activate, or publish an authoritative artifact."
)
# Observational only: never parse or execute a tool call found in assistant text.
_DSML = re.compile(r"<[｜|]DSML[｜|]\s*(?:tool_calls|calls|invoke|parameter)\b")


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def render_trial(trial):
    if not isinstance(trial, dict) or set(trial) != {"trial_id", "track", "task", "source_spans"}:
        raise ValueError("Expected only candidate-visible Tender v1 trial fields")
    if not _nonempty(trial["trial_id"]) or trial["track"] not in _TRACKS or not _nonempty(trial["task"]):
        raise ValueError("Invalid trial ID, track or task")
    spans = trial["source_spans"]
    if not isinstance(spans, list) or not spans:
        raise ValueError("At least one source span is required")
    seen = set()
    material = []
    for span in spans:
        if not isinstance(span, dict) or set(span) != {"source_id", "span_id", "verbatim_text"}:
            raise ValueError("Unexpected source span fields")
        if not all(_nonempty(span[k]) for k in ("source_id", "span_id", "verbatim_text")):
            raise ValueError("Invalid source span")
        key = (span["source_id"], span["span_id"])
        if key in seen:
            raise ValueError("Duplicate source locator")
        seen.add(key)
        material.append(f"[source_id={key[0]}; span_id={key[1]}]\n{span['verbatim_text']}")
    return "\n\n".join(["Task", trial["task"], "",
                       "Source material (the complete supplied scope for this task):",
                       *material, "", _TRAILER])


def prepare_trial(args, **kwargs):
    try:
        prompt = render_trial(args.get("trial"))
    except (ValueError, TypeError, KeyError) as exc:
        return json.dumps({"status": "INVALID_TRIAL", "reason": str(exc)})
    return json.dumps({"status": "PREPARED", "contract": _CONTRACT,
                       "trial_id": args["trial"]["trial_id"], "prompt": prompt,
                       "prompt_sha256": _sha(prompt), "prompt_bytes": len(prompt.encode("utf-8"))},
                      ensure_ascii=False)


def inspect_artifact(args, **kwargs):
    text = args.get("candidate_text")
    if not isinstance(text, str):
        return json.dumps({"status": "INVALID_ARTIFACT"})
    observation = "EMPTY" if not text.strip() else (
        "PROTOCOL_MARKUP_PRESENT" if _DSML.search(text) else "NONEMPTY_TEXT_UNASSESSED")
    custody = args.get("output_custody")
    validity = "UNMEASURED"
    comparative_claim_valid = None
    if custody is not None:
        if not isinstance(custody, dict) or set(custody) != {
                "verifier_visible", "expected_sha256", "observed_sha256"}:
            return json.dumps({"status": "INVALID_ARTIFACT", "reason": "Invalid output_custody"})
        visible = custody["verifier_visible"] is True
        hashes_match = (_nonempty(custody["expected_sha256"]) and
                        custody["expected_sha256"] == custody["observed_sha256"])
        comparative_claim_valid = visible and hashes_match
        validity = "SUPPORTED" if comparative_claim_valid else "APPARATUS_INVALID"
    return json.dumps({"status": observation, "candidate_sha256": _sha(text),
                       "candidate_bytes": len(text.encode("utf-8")),
                       "semantic_assessment": "NOT_RUN", "native_execution_verified": False,
                       "V1_APPARATUS": validity,
                       "comparative_claim_valid": comparative_claim_valid})
