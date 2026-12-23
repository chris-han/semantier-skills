"""Print a browser_exec arguments object. This helper has no browser access."""

import argparse
import json
import re
from pathlib import Path

from observe import ACTIONS, SITES, fingerprint


def prepare(site, query, request_id, *, action="inspect", turn_sha256=None):
    """Generate reviewable, self-contained code for one named Hermes browser_exec call."""
    if site not in SITES or action not in ACTIONS:
        raise ValueError("Unsupported site or action")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", request_id) or not query.strip():
        raise ValueError("Invalid request")
    source = Path(__file__).with_name("observe.py").read_text(encoding="utf-8")
    folder = Path(__file__).parent
    page = (folder / "page.js").read_text(encoding="utf-8")
    request = dict(
        platform=site,
        query=query,
        request_id=request_id,
        action=action,
        collector_sha256=fingerprint(source + page),
    )
    if action == "read_turn":
        if site != "doubao" or not re.fullmatch(r"[0-9a-f]{64}", turn_sha256 or ""):
            raise ValueError("A visible Doubao conversation and message pair digest are required")
        request["turn_sha256"] = turn_sha256
    elif turn_sha256 is not None:
        raise ValueError("A pinned existing turn is read-only")
    return source + "\n" + f"observe({request!r}, {page!r}, cdp, click_at_xy)\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=SITES)
    parser.add_argument("query")
    parser.add_argument("request_id")
    parser.add_argument("--action", default="inspect", choices=ACTIONS)
    parser.add_argument("--turn-sha256")
    args = parser.parse_args()
    print(
        json.dumps(
            {
                "code": prepare(
                    args.platform,
                    args.query,
                    args.request_id,
                    action=args.action,
                    turn_sha256=args.turn_sha256,
                ),
                "session": args.request_id,
            },
            ensure_ascii=False,
        )
    )
