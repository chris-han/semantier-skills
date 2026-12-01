"""Deterministic checks; acquisition stays with Hermes' native browser tools."""
import json
from datetime import datetime
from math import isfinite
from statistics import median


def browser_status(args, **kwargs):
    try:
        from agent.desktop_browser_target import current_browser_turn

        turn = current_browser_turn()
    except ImportError:
        turn = None

    bound = bool(
        turn and turn.kind == "VISIBLE_PANE" and not turn.closed
        and turn.native_failure is None and turn.binding.guest_id is not None
        and (turn.live_check is None or turn.live_check())
    )
    return json.dumps({
        "status": "DESKTOP_PREVIEW_BOUND" if bound else "DESKTOP_PREVIEW_UNVERIFIED",
        "embedded_tab_verified": bound,
        "authentication_verified": False,
        "next": "Use desktop_preview read and drive_preview elements to confirm the selected visible WeChat tab.",
    })


def _timestamp(value):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else None
    except (AttributeError, ValueError, TypeError):
        return None


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _observation(row):
    if not isinstance(row, dict):
        return False
    if not all(_text(row.get(k)) for k in ("article_id", "account", "source_ref", "article_type", "position")):
        return False
    if type(row.get("reads")) is not int or row["reads"] < 0 or row.get("exact") is not True:
        return False
    if row.get("read_metric") not in ("read_users", "read_views"):
        return False
    start, end = _timestamp(row.get("published_at")), _timestamp(row.get("observed_at"))
    window = row.get("window_hours")
    return bool(start and end and _number(window) and window > 0
                and abs((end - start).total_seconds() / 3600 - window) <= 1)


def evidence_check(args, **kwargs):
    article = args.get("article")
    completion = args.get("completion")
    baseline = args.get("baseline")
    errors = []
    if not _observation(article):
        errors.append("READS_MISSING_OR_INVALID")
    if not isinstance(completion, dict):
        errors.append("COMPLETION_MISSING")
    else:
        rate = completion.get("rate")
        if (not _number(rate) or not 0 <= rate <= 1
                or not _text(completion.get("source_ref"))
                or not _text(completion.get("definition"))
                or completion.get("measurement") not in ("platform_observed", "authorized_measured")
                or not isinstance(article, dict)
                or completion.get("window_hours") != article.get("window_hours")
                or _timestamp(completion.get("observed_at")) is None
                or _timestamp(completion.get("observed_at")) != _timestamp(article.get("observed_at"))):
            errors.append("COMPLETION_INVALID_OR_INCOMPARABLE")
    ratio = None
    baseline_median = None
    if not isinstance(baseline, list) or len(baseline) < 10 or not _observation(article):
        errors.append("BASELINE_INSUFFICIENT")
    else:
        keys = ("account", "read_metric", "window_hours", "article_type", "position")
        ids = [row.get("article_id") for row in baseline if isinstance(row, dict)]
        if (not all(_observation(row) for row in baseline)
                or len(set(ids)) != len(baseline)
                or article["article_id"] in ids
                or not all(all(row.get(k) == article.get(k) for k in keys) for row in baseline)
                or not all(_timestamp(row["published_at"]) < _timestamp(article["published_at"]) for row in baseline)):
            errors.append("BASELINE_INCOMPARABLE")
        else:
            baseline_median = median(row["reads"] for row in baseline)
            if baseline_median <= 0:
                errors.append("BASELINE_ZERO")
            else:
                ratio = article["reads"] / baseline_median
    return json.dumps({
        "status": "FORMAT_EVIDENCE_INSUFFICIENT" if errors else "FORMAT_EVIDENCE_STRUCTURALLY_COMPLETE",
        "errors": errors, "relative_popularity": ratio, "baseline_median": baseline_median,
        "source_authenticity_verified": False,
        "format_effectiveness_verified": False,
    }, ensure_ascii=False)
