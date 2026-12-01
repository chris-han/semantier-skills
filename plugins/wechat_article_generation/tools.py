"""Deterministic checks; acquisition stays with Hermes' native browser tools."""
import json
from datetime import datetime, time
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
    return type(value) is int or (type(value) is float and isfinite(value))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _source(row):
    source = row.get("source")
    if isinstance(source, dict) and all(_text(source.get(k)) for k in ("provider", "series", "ref")):
        return source["provider"], source["series"]
    return None


def _measurement(row):
    start, end, collected = (
        _timestamp(row.get(key))
        for key in ("measurement_start", "measurement_end", "collected_at")
    )
    if start and end and collected and start < end <= collected:
        return start, end
    return None


def _window(row):
    published = _timestamp(row.get("published_at"))
    measurement = _measurement(row)
    basis = row.get("window_basis")
    if not published or not measurement:
        return None
    start, end = measurement
    if basis == "publication_elapsed":
        anchor = published
    elif basis == "publication_day":
        local_publication = published.astimezone(start.tzinfo)
        anchor = datetime.combine(local_publication.date(), time.min, start.tzinfo)
    else:
        return None
    if start < anchor or end <= published:
        return None
    return basis, start - anchor, end - anchor


def _read_signature(row):
    if not isinstance(row, dict) or not all(
        _text(row.get(k)) for k in ("article_id", "account", "article_type", "position", "metric_definition")
    ):
        return None
    if type(row.get("reads")) is not int or row["reads"] < 0 or row.get("exact") is not True:
        return None
    source, window = _source(row), _window(row)
    if row.get("read_metric") not in ("read_users", "read_views") or not source or not window:
        return None
    return (
        row["account"], row["read_metric"], row["metric_definition"],
        row["article_type"], row["position"], source, window,
    )


def _valid_completion(completion, article):
    window = _measurement(completion)
    rate = completion.get("rate")
    count = completion.get("denominator_count")
    return (
        _number(rate) and 0 <= rate <= 1
        and _text(completion.get("definition"))
        and completion.get("denominator_metric") in ("read_users", "read_views")
        and (count is None or (type(count) is int and count > 0))
        and completion.get("measurement") in ("platform_observed", "authorized_measured")
        and _source(completion) is not None
        and isinstance(article, dict)
        and _text(article.get("article_id")) and completion.get("article_id") == article["article_id"]
        and window is not None and window == _measurement(article)
    )


def evidence_check(args, **kwargs):
    article = args.get("article")
    completion = args.get("completion")
    baseline = args.get("baseline")
    errors = []
    signature = _read_signature(article)
    if not signature:
        errors.append("READS_MISSING_OR_INVALID")
    if not isinstance(completion, dict):
        errors.append("COMPLETION_MISSING")
    elif not _valid_completion(completion, article):
        errors.append("COMPLETION_INVALID_OR_INCOMPARABLE")
    ratio = None
    baseline_median = None
    if not isinstance(baseline, list) or len(baseline) < 10 or not signature:
        errors.append("BASELINE_INSUFFICIENT")
    elif any(_read_signature(row) != signature for row in baseline):
        errors.append("BASELINE_INCOMPARABLE")
    else:
        ids = {row["article_id"] for row in baseline}
        published = _timestamp(article["published_at"])
        if (
            len(ids) != len(baseline) or article["article_id"] in ids
            or any(_timestamp(row["published_at"]) >= published for row in baseline)
        ):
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
