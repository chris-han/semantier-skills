"""Bind visible turns. OpenCLI and reference adaptations are detailed in ../NOTICE.md."""

import base64
from datetime import datetime, timezone
import hashlib
import os
import time
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlsplit

ACTIONS = ("inspect", "collect", "resume", "review", "finish_draft", "pause", "read_turn")
SITES = {
    "doubao": "https://www.doubao.com/chat",
    "yuanbao": "https://yuanbao.tencent.com/",
    "deepseek": "https://chat.deepseek.com/",
    "qianwen": "https://www.qianwen.com/",
    "kimi": "https://www.kimi.com/",
}
ROUTES = {
    "doubao": r"/chat(?:/[\w-]+)?",
    "yuanbao": r"/(?:chat/[\w-]+(?:/[\w-]+)?)?",
    "deepseek": r"/(?:a/chat/s/[\w-]+)?",
    "qianwen": r"/(?:chat/[\w-]+)?",
    "kimi": r"/(?:chat/[\w-]+)?",
}
BLANK = {
    "doubao": r"/chat",
    "yuanbao": r"/(?:chat/[\w-]+)?",
    "deepseek": r"/",
    "qianwen": r"/",
    "kimi": r"/",
}


def lines(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def fingerprint(text):
    return hashlib.sha256(lines(text).encode("utf-8")).hexdigest()


def access(site, state):
    surface = "https://" + urlsplit(SITES[site]).netloc
    if state.get("challenge"):
        return "verification_required"
    if state.get("login"):
        return "login_required"
    if state.get("surface") != surface or not re.fullmatch(ROUTES[site], state.get("path", ""), re.ASCII):
        return "unexpected_surface"
    return None


def precondition(site, state):
    if reason := access(site, state):
        return reason
    if not re.fullmatch(BLANK[site], state["path"], re.ASCII) or state["turns"] or state.get("existing"):
        return "conversation_not_empty"
    if state.get("editorCount") != 1:
        return "composer_unavailable"
    if state.get("draft") or state.get("attachments"):
        return "draft_or_attachment"
    if state.get("generating"):
        return "already_generating"
    return None


def validate_turn_pin(site, action, pin):
    if pin is None and action != "read_turn":
        return
    if (
        site != "doubao"
        or action not in {"read_turn", "resume"}
        or not isinstance(pin, str)
        or not re.fullmatch("[0-9a-f]{64}", pin)
    ):
        raise ValueError("Invalid read-only turn pin")


def pair_digest(binding):
    return fingerprint("\n".join(binding[k] for k in ("path", "user", "assistant")))


def bind(site, query, before, after, previous=None, *, turn_sha256=None):
    """Bind a fresh submission or verify an existing turn without sending."""
    if before is None:
        if site != "doubao" or turn_sha256 is None:
            return None
    elif precondition(site, before):
        return None
    elif turn_sha256 is not None and (site != "doubao" or not previous):
        return None
    if previous is not None and (not previous.get("path") or not previous.get("user")):
        return None
    if access(site, after) or after.get("draft"):
        return None
    route = after["path"]
    if site == "yuanbao" and before["path"] != "/" and route.split("/")[:3] != before["path"].split("/")[:3]:
        return None
    if site == "doubao" and route.startswith(("/chat/local_", "/chat/temp_")):
        return None
    if re.fullmatch(BLANK[site], route, re.ASCII):
        return None
    turns = after["turns"]
    if [t["role"] for t in turns] not in (["user"], ["user", "assistant"]):
        return None
    user = turns[0]
    if not user.get("id") or lines(user["text"]).strip() != lines(query).strip():
        return None
    ids = set((before or {}).get("known", ()))
    if any(t.get("id") in ids for t in turns):
        return None
    current = {"path": route, "user": user["id"], "assistant": turns[-1]["id"] if len(turns) == 2 else None}
    if site == "doubao":
        if ":position-" in current["user"]:
            return None
        # Doubao renders a streaming reply shell before exposing its message ID.
        # The shell has no durable identity and cannot constitute a complete turn.
        if ":position-" in (current["assistant"] or ""):
            current["assistant"] = None
    if turn_sha256 is not None:
        if not current["assistant"] or pair_digest(current) != turn_sha256:
            return None
        # A recorded placeholder can resolve only against the independently
        # witnessed pair. Never replace a real reply ID or relax route/user checks.
        if previous and previous.get("assistant") == "assistant:position-1":
            previous = {**previous, "assistant": None}
    if previous and any(previous.get(k) and previous[k] != value for k, value in current.items()):
        return None
    return current


def completed(state, binding):
    turns = state["turns"]
    if not binding or state.get("path") != binding["path"] or len(turns) != 2:
        return False
    if any(state.get(flag) for flag in ("generating", "interrupted", "login", "challenge")):
        return False
    user, reply = turns
    text = reply["text"].strip()
    return bool(
        user["id"] == binding["user"] == reply.get("parent")
        and reply["id"]
        and reply["id"] == binding["assistant"]
        and reply.get("done")
        and text
        and text != user["text"].strip()
        and not re.fullmatch(
            r"(?:正在)?(?:思考|搜索|生成|回答|加载|查找|联网搜索|深度思考)(?:中)?[.。\s…]*|[.。\s…]+", text
        )
    )


def claim(directory, request, before):
    """Reserve a send in the current tool workspace. A lost response never releases it."""
    path = directory / "submission.json"
    pinned = {key: request[key] for key in ("request_id", "platform", "query")}
    try:
        with path.open("x", encoding="utf-8") as stream:
            json.dump({"request": pinned, "before": before}, stream, ensure_ascii=False)
    except FileExistsError:
        if json.loads(path.read_text(encoding="utf-8"))["request"] != pinned:
            raise ValueError("Request identity is already bound to another observation")
        return None
    return before


def events(directory, request):
    for event in sorted(directory.glob("event-*.txt"), reverse=True):
        if event.is_symlink():
            continue
        item = json.loads(event.read_text(encoding="utf-8"))
        if all(item.get(k) == request[k] for k in ("platform", "request_id", "query")):
            yield item


def owns_unsent_draft(directory, request, state):
    if (directory / "submission.json").exists():
        return False
    item = next(events(directory, request), {})
    return (
        item.get("status") == "blocked"
        and item.get("reason") == "send_control_unavailable"
        and item.get("submission") == "not_sent"
        and item.get("model_label") == state.get("model")
        and item.get("search_mode") == state.get("search")
    )


def public_url(value):
    """Preserve exact safe links. Withhold credential-bearing or ambiguous targets."""
    try:
        url = urlsplit(value)
        if (
            url.scheme not in ("https", "http")
            or not url.hostname
            or url.username is not None
            or url.password is not None
            or any(c.isspace() for c in value)
            or "\\" in value
        ):
            return None
        if any(
            re.search(r"token|secret|passw|session|auth|signature|key|code|ticket", key, re.I)
            for key, _ in parse_qsl(url.query, keep_blank_values=True)
        ):
            return None
        if re.search(r"token=|bearer |sessionid|signature=|authorization=", value, re.I):
            return None
        return value
    except (TypeError, ValueError):
        return None


def citations(markers, rows, cards=None):
    """Resolve a displayed marker to one unambiguous displayed reference on this turn."""

    def normalized(item):
        return {
            "marker": item.get("marker", "").strip(),
            "title": item.get("title", "").strip(),
            "url": public_url(item.get("url") or ""),
            "context": item.get("context", "").strip(),
            "locator": item["locator"],
        }

    def number(marker):
        match = re.fullmatch(r"(?:\[(\d+)\]|【(\d+)】|(\d+))", marker)
        return next(v for v in match.groups() if v) if match else None

    panel = []
    for item in rows:
        row = normalized(item)
        source = item.get("source", "").strip()
        if not item.get("url") and row["title"] and source and row["context"]:
            row.update(source=source, url_status="not_exposed")
        panel.append(row)
    matched = set()
    result = []

    def expand():
        for item in markers:
            group = (cards or {}).get(item.get("badge"))
            if not group:
                yield item
                continue
            for index, card in enumerate(group):
                yield dict(item, locator=f"{item['locator']}:card:{index}", card=card)

    for item in expand():
        occurrence = normalized(item)
        if occurrence["url"] and urlsplit(occurrence["url"]).netloc == "link.wtturl.cn":
            targets = [
                value for key, value in parse_qsl(urlsplit(occurrence["url"]).query) if key == "target"
            ]
            if targets == [occurrence["marker"]] and public_url(occurrence["marker"]):
                occurrence["displayed_url"] = occurrence["marker"]
        if item.get("url_origin") == "displayed_text":
            occurrence["url_origin"] = "displayed_text"
        if "badge" in item:
            occurrence.update(marker_type=item.get("badge_kind", "source_icon"), badge=item["badge"])
        key = number(occurrence["marker"])
        candidates = []
        if "badge" in item:
            card = item.get("card")
            if card and all(card.get(k) for k in ("source", "title", "context")):
                if occurrence["marker_type"] == "source_label" and occurrence["marker"] == card["source"]:
                    target = public_url(card.get("url") or "")
                    occurrence.update(
                        source=card["source"],
                        title=card["title"],
                        source_context=card["context"],
                        source_locator=occurrence["locator"],
                        source_url=target,
                        url=target,
                    )
                    if target:
                        occurrence["url_origin"] = "copy_link"
                    else:
                        occurrence["url_status"] = (
                            "withheld" if card.get("url") or card.get("withheld") else "not_exposed"
                        )
                candidates = [
                    r
                    for r in panel
                    if all(r.get(k) == card[k] for k in ("source", "title", "context"))
                    and (not card.get("url") or card["url"] == r["url"])
                ]
        elif occurrence["url"]:
            # A text fragment selects a passage of the exact listed document. Keep both observed addresses.
            target = occurrence["url"]
            document = (
                target.split("#:~:text=", 1)[0]
                if urlsplit(target).fragment.startswith(":~:text=")
                else target
            )
            candidates = [
                r for r in panel if r["url"] in {target, document} and (not key or number(r["marker"]) == key)
            ]
        elif not item.get("url") and key:
            candidates = [r for r in panel if number(r["marker"]) == key]
        if len(candidates) == 1 and (
            candidates[0]["url"] or candidates[0].get("url_status") == "not_exposed"
        ):
            ref = candidates[0]
            occurrence.update(
                url=occurrence["url"] or ref["url"],
                title=ref["title"] or occurrence["title"],
                source_locator=ref["locator"],
                source_url=ref["url"],
                source_context=ref["context"],
            )
            if not ref["url"]:
                occurrence.update(source=ref["source"], url_status="not_exposed")
        if occurrence["title"] == "autolink":
            occurrence.update(title="", title_status="not_exposed")
        if (occurrence["url"] or occurrence.get("source_locator")) and occurrence["context"]:
            occurrence["classification"] = "inline_cited"
            if occurrence.get("source_locator"):
                matched.add((occurrence["source_locator"], occurrence["source_url"]))
        else:
            occurrence.update(classification="unresolved", reason="no_unambiguous_visible_target")
        result.append(occurrence)
    for row in panel:
        if (row["locator"], row["url"]) in matched:
            continue
        if row["url"] or row.get("url_status") == "not_exposed":
            row["classification"] = "listed_source"
        else:
            row.update(classification="unresolved", reason="panel_target_unavailable")
        result.append(row)
    return result


def observe(request, page, cdp, click_at_xy):
    site, query, action = request["platform"], request["query"], request["action"]
    if action not in ACTIONS:
        raise ValueError("Unknown observation action")
    owner = action == "read_turn"
    turn_sha256 = request.get("turn_sha256")
    validate_turn_pin(site, action, turn_sha256)
    directory = Path(os.environ["BH_AGENT_WORKSPACE"]) / ("observation-" + request["request_id"])
    if directory.is_symlink():
        raise ValueError("Invalid observation directory")
    directory.mkdir(mode=0o700, exist_ok=True)
    reserved = directory / "submission.json"
    revisions = [
        p for p in directory.glob("observation-*.txt") if re.fullmatch(r"observation-\d+\.txt", p.name)
    ]
    result = max(revisions, key=lambda p: int(p.stem.split("-")[1]), default=directory / "observation.txt")
    checkpoint = directory / "binding.json"
    state, binding, before = {}, None, None
    prior = None
    screenshots = []
    record = {k: v for k, v in request.items() if k != "action"}
    record.update(
        product_surface=SITES[site], evidence=screenshots, citations=[], citation_status="unavailable"
    )

    def report(status, reason=None):
        record.update(
            status=status,
            reason=reason,
            observed_at=datetime.now(timezone.utc).isoformat(),
            model_label=state.get("model"),
            search_mode=state.get("search"),
            submission=("owner_submitted" if owner else "confirmed")
            if binding
            else "uncertain"
            if reserved.exists()
            else "not_sent",
        )
        if binding:
            record.update(
                conversation=binding["path"], user_turn=binding["user"], assistant_turn=binding["assistant"]
            )
        name = result.name if status in ("complete", "partial") else "event-" + str(time.time_ns()) + ".txt"
        with (directory / name).open("x", encoding="utf-8", newline="\n") as f:
            json.dump(record, f, ensure_ascii=False, sort_keys=True)
        print(
            json.dumps(
                dict(
                    status=status,
                    reason=reason,
                    submission=record["submission"],
                    observation=directory.name + "/" + name,
                    screenshots=len(screenshots),
                    observation_sha256=hashlib.sha256((directory / name).read_bytes()).hexdigest(),
                    answer_sha256=record.get("answer_sha256"),
                    model=record["model_label"],
                    citation_status=record["citation_status"],
                    answer_changed=record.get("answer_changed", False),
                ),
                ensure_ascii=False,
            )
        )

    failure = None
    step = "attach"
    panel_opened = False

    def evaluate(expression):
        nonlocal failure
        response = cdp("Runtime.evaluate", expression=expression, returnByValue=True, _response_timeout=30)
        if response.get("exceptionDetails") or "value" not in response["result"]:
            details = response.get("exceptionDetails", {})
            failure = "evaluation_" + str(details.get("lineNumber", "unavailable"))
            raise RuntimeError("Page inspection failed")
        return response["result"]["value"]

    def read(operation="turn", offset=0):
        nonlocal step
        step = operation
        args = json.dumps([site, operation, query, offset, panel_opened, owner], ensure_ascii=True)
        return evaluate("(" + page + ")(..." + args + ")")

    def receipt_matches():
        pinned = json.loads(reserved.read_text(encoding="utf-8"))
        if pinned["request"] != {key: request[key] for key in ("request_id", "platform", "query")}:
            raise ValueError("Different request bound to this workspace receipt")
        return pinned["before"]

    def resolve_turn(current):
        return bind(site, query, before, current, binding, turn_sha256=turn_sha256)

    def same_turn(stage, current):
        return (
            resolve_turn(current)
            and completed(current, binding)
            and current["turns"] == stage["turns"]
            and current.get("markers") == stage.get("markers")
            and current.get("panel") == stage.get("panel")
        )

    def capture(clip, surface, offset, verify):
        if not clip:
            return False
        encoded = cdp(
            "Page.captureScreenshot",
            format="png",
            clip=clip,
            captureBeyondViewport=False,
            _response_timeout=30,
        )["data"]
        if not verify():
            return False
        data = base64.b64decode(encoded, validate=True)
        digest = hashlib.sha256(data).hexdigest()
        name = "visible-" + digest + ".png"
        try:
            with (directory / name).open("xb") as f:
                f.write(data)
        except FileExistsError:
            stored = directory / name
            if stored.is_symlink() or stored.read_bytes() != data:
                return False
        screenshots.append(dict(file=name, sha256=digest, bytes=len(data), offset=offset, surface=surface))
        return True

    def snapshot(stage, panel=False):
        offset = 0
        for _ in range(10):
            read("revealPanel" if panel else "reveal", offset)
            time.sleep(0.35)
            current = read("clipPanel" if panel else "clip", offset)
            if not same_turn(stage, current) or not capture(
                current.get("clip"),
                "source_panel" if panel else "answer",
                offset,
                lambda: same_turn(stage, read()),
            ):
                return False
            if current.get("next") is None:
                return True
            if current["next"] <= offset:
                return False
            offset = current["next"]
        return False

    def mouse(x=1, y=1):
        cdp("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, _response_timeout=15)

    def visible_cards(stage, index):
        # An icon may have several pages. Require a new popup, one complete sequence
        # and the same bound answer throughout. Only page within the popup.
        mouse()
        time.sleep(0.7)
        read("badgeReveal", index)
        time.sleep(0.45)
        current = read("badge", index)
        if not same_turn(stage, current) or current.get("card") or not current.get("badgePoint"):
            return []
        mouse(**current["badgePoint"])
        group = []
        total = None
        while len(group) < 8:
            previous = None
            for _ in range(13):
                time.sleep(0.28)
                current = read("badge", index)
                if not same_turn(stage, current):
                    return []
                card = current.get("card")
                if card and card == previous and card["current"] == len(group) + 1:
                    break
                previous = card
            else:
                return []
            if total is None:
                total = card["total"]
            if total != card["total"] or not 1 <= total <= 8 or card["item"] in group:
                break

            def unchanged():
                check = read("badge", index)
                return same_turn(stage, check) and check.get("card") == card

            if not capture(card["clip"], "source_card", [index, len(group)], unchanged):
                break
            group.append(card["item"])
            if len(group) == total:
                return group
            if not card.get("next"):
                break
            click_at_xy(card["next"]["x"], card["next"]["y"])
        return []

    if any(path.is_symlink() for path in (reserved, checkpoint, result)):
        raise ValueError("Invalid observation member")
    if owner:
        if reserved.exists() or checkpoint.exists():
            raise ValueError("A submitted request cannot become an owner observation")
        if result.exists():
            prior = json.loads(result.read_text(encoding="utf-8"))
            if (
                prior.get("submission") != "owner_submitted"
                or any(prior.get(k) != request[k] for k in ("request_id", "platform", "query", "turn_sha256"))
                or prior["answer_sha256"] != fingerprint(prior["answer"])
            ):
                raise ValueError("Different owner turn")
            record["prior_observation_sha256"] = hashlib.sha256(result.read_bytes()).hexdigest()
            result = directory / ("observation-" + str(time.time_ns()) + ".txt")
    elif reserved.exists():
        before = receipt_matches()
        if result.exists():
            cached = json.loads(result.read_text(encoding="utf-8"))
            if any(
                cached.get(key) != request[key] for key in ("request_id", "platform", "query")
            ) or cached.get("answer_sha256") != fingerprint(cached["answer"]):
                raise ValueError("Invalid previous observation")
            if turn_sha256 is not None and cached.get("turn_sha256") != turn_sha256:
                raise ValueError("Different retained turn")
        if result.exists() and action == "review":
            prior = cached
            record["prior_observation_sha256"] = hashlib.sha256(result.read_bytes()).hexdigest()
            result = directory / ("observation-" + str(time.time_ns()) + ".txt")
        elif result.exists():
            data = cached
            print(
                json.dumps(
                    dict(
                        status=data["status"],
                        observation=directory.name + "/" + result.name,
                        observation_sha256=hashlib.sha256(result.read_bytes()).hexdigest(),
                        submission="retained",
                        answer_sha256=data["answer_sha256"],
                    )
                )
            )
            return
        if prior and site == "doubao":
            turn_sha256 = prior.get("turn_sha256")
        if checkpoint.exists():
            binding = json.loads(checkpoint.read_text(encoding="utf-8"))
            if (
                not isinstance(binding, dict)
                or not binding.get("path")
                or not binding.get("user")
                or "assistant" not in binding
            ):
                raise ValueError("Incomplete turn checkpoint")
            if not binding["assistant"]:
                # A user-only checkpoint can precede the first reply. A later
                # interruption already records that reply in the original event.
                for saved in events(directory, request):
                    if (
                        saved.get("assistant_turn")
                        and saved.get("conversation") == binding.get("path")
                        and saved.get("user_turn") == binding.get("user")
                    ):
                        binding["assistant"] = saved["assistant_turn"]
                        break
        # An existing reservation is always read-only, including after a crash.
    elif action in {"resume", "review"} or checkpoint.exists() or result.exists():
        return report("blocked", "missing_submission_receipt")
    try:
        cdp("Page.bringToFront", _response_timeout=15)
        if before is not None and not binding:
            # The same question can occur in two chats. Only the submitting call
            # can establish a new route. Never adopt another tab after a lost send.
            state = read()
            if state.get("challenge") or state.get("login"):
                return report("blocked", access(site, state))
            return report("uncertain", "unconfirmed_conversation")
        reopening = False
        if (
            before is not None
            and binding
            and action in {"resume", "review"}
            and evaluate("location.href") == "about:blank"
        ):
            path = binding.get("path", "")
            if (
                not re.fullmatch(ROUTES[site], path, re.ASCII)
                or re.fullmatch(BLANK[site], path, re.ASCII)
                or precondition(site, before)
            ):
                return report("blocked", "invalid_checkpoint")
            step = "reopen"
            response = cdp(
                "Page.navigate", url="https://" + urlsplit(SITES[site]).netloc + path, _response_timeout=30
            )
            if response.get("errorText"):
                return report("blocked", "navigation_failed")
            reopening = True
        if before is None and not owner:
            if evaluate("location.href") == "about:blank":
                step = "navigate"
                response = cdp("Page.navigate", url=SITES[site], _response_timeout=30)
                if response.get("errorText"):
                    return report("blocked", "navigation_failed")
            deadline = time.monotonic() + 50
            while True:
                try:
                    state = read("baseline")
                except RuntimeError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.5)
                    continue
                failure = None
                if state.get("login") or state.get("challenge"):
                    return report("blocked", access(site, state))
                if (
                    state.get("editorCount") and (action != "finish_draft" or state.get("draft"))
                ) or time.monotonic() >= deadline:
                    break
                time.sleep(0.6)
            if action == "inspect":
                record["composer"] = dict(
                    count=state.get("editorCount"),
                    has_draft=bool(state.get("draft")),
                    attachments=bool(state.get("attachments")),
                    existing=bool(state.get("existing")),
                )
            finishing = action == "finish_draft"
            if finishing:
                # The previous attempt proved that it typed this exact query and made no click.
                if state.get("draft") != query or not owns_unsent_draft(directory, request, state):
                    return report("blocked", "unverified_draft")
                state = {**state, "draft": ""}
            if reason := precondition(site, state):
                return report("blocked", reason)
            if action == "inspect":
                return report("ready")
            time.sleep(0.7)
            check = read("baseline")
            if finishing:
                if check.get("draft") != query or any(
                    check.get(k) != state.get(k) for k in ("model", "search")
                ):
                    return report("blocked", "draft_changed")
                check = {**check, "draft": ""}
            if precondition(site, check) or check["path"] != state["path"]:
                return report("blocked", "composer_changed")
            before = check
            if not finishing:
                focus = read("focus")
                if not focus.get("focused") or precondition(site, focus) or focus["path"] != before["path"]:
                    return report("blocked", "focus_unavailable")
                step = "insert"
                cdp("Input.insertText", text=query, _response_timeout=20)
            deadline = time.monotonic() + 8
            last = None
            while time.monotonic() < deadline:
                state = read("ready")
                if reason := access(site, state):
                    return report("blocked", reason)
                if any(state[k] != before[k] for k in ("model", "search", "path")):
                    return report("blocked", "composer_changed")
                if state.get("draft") != query or precondition(site, {**state, "draft": ""}):
                    return report("blocked", "draft_mismatch")
                if state["send"] and state["send"] == last:
                    break
                last = state["send"]
                time.sleep(0.4)
            else:
                return report("blocked", "send_control_unavailable")
            if not claim(directory, request, before):
                return report("uncertain", "request_already_reserved")
            step = "send"
            click_at_xy(state["send"]["x"], state["send"]["y"])

        deadline = time.monotonic() + 90
        confirmation_deadline = time.monotonic() + (50 if reopening else 25)
        stable, since = None, 0
        while time.monotonic() < deadline:
            time.sleep(0.7)
            state = read()
            if state.get("challenge") and "verification_seen_at" not in record:
                # Allow the owner to complete verification in this same tab.
                # No challenge data, keyboard events, clicks or navigation.
                record["verification_seen_at"] = datetime.now(timezone.utc).isoformat()
                with (directory / ("verification-" + str(time.time_ns()) + ".txt")).open(
                    "x", encoding="utf-8"
                ) as f:
                    json.dump(
                        {"observed_at": record["verification_seen_at"], "status": "verification_required"}, f
                    )
                started = time.monotonic()
                while state.get("challenge") and time.monotonic() - started < 110:
                    time.sleep(2)
                    state = read()
                elapsed = time.monotonic() - started
                deadline += elapsed
                confirmation_deadline += elapsed
                stable = None
            if reason := access(site, state):
                return report("blocked", reason)
            bound = resolve_turn(state)
            if not bound:
                if owner:
                    return report("blocked", "owner_turn_mismatch")
                if (
                    reopening
                    and state.get("path") == binding["path"]
                    and not state.get("draft")
                    and not state.get("turns")
                    and time.monotonic() < confirmation_deadline
                ):
                    continue
                if binding or time.monotonic() >= confirmation_deadline:
                    return report("uncertain", "turn_binding_failed")
                continue
            reopening = False
            if binding is None and not owner:
                with checkpoint.open("x", encoding="utf-8") as f:
                    json.dump(bound, f)
            binding = bound
            if action == "pause":
                return report("interrupted", "observation_paused_after_confirmation")
            if state.get("interrupted"):
                return report("interrupted", "generation_interrupted")
            if not completed(state, binding):
                stable = None
                continue
            signature = [state[k] for k in ("turns", "markers", "panel")]
            if stable != signature:
                stable, since = signature, time.monotonic()
            elif time.monotonic() - since >= 1.5:
                break
        else:
            return report("interrupted" if binding else "uncertain", "completion_not_confirmed")
        cards = {}
        if site in {"yuanbao", "doubao"}:
            for item in state["markers"]:
                if "badge" in item:
                    cards[item["badge"]] = visible_cards(state, item["badge"])
            if cards:
                mouse()
                time.sleep(0.8)
                current = read()
                if not same_turn(state, current):
                    return report("interrupted", "answer_changed")
                state = current
        if state.get("panelUnavailable") and not state.get("panelPoint"):
            read("showSources")
            time.sleep(0.4)
            current = read()
            if not same_turn(state, current):
                return report("interrupted", "answer_changed")
            state = current
        if state.get("panelPoint"):
            current = read()
            if current.get("panelPoint") != state["panelPoint"] or not same_turn(state, current):
                return report("interrupted", "panel_changed")
            click_at_xy(state["panelPoint"]["x"], state["panelPoint"]["y"])
            panel_opened = True
            for attempt in range(8):
                time.sleep(0.65)
                current = read()
                if current.get("panel") or not completed(current, binding):
                    break
            if (
                not resolve_turn(current)
                or not completed(current, binding)
                or current["turns"] != state["turns"]
                or current.get("markers") != state["markers"]
            ):
                return report("interrupted", "answer_changed")
            current["panelUnavailable"] = not current["panel"]
            state = current
        if site == "doubao":
            record["turn_sha256"] = pair_digest(binding)
        answer = lines(state["turns"][-1]["text"])
        if prior:
            if (
                prior["conversation"] != binding["path"]
                or prior["user_turn"] != binding["user"]
                or prior["assistant_turn"] != binding["assistant"]
            ):
                return report("interrupted", "turn_changed_since_observation")
            record["answer_changed"] = prior["answer_sha256"] != fingerprint(answer)
        refs = citations(state["markers"], state["panel"], cards)
        if state["panelUnavailable"]:
            refs.append(
                dict(
                    classification="unresolved",
                    marker="",
                    locator="source-panel",
                    title="",
                    url=None,
                    context="",
                    reason="advertised_sources_unavailable",
                )
            )
        incomplete = any(ref["classification"] == "unresolved" for ref in refs)
        record.update(
            answer=answer,
            answer_sha256=fingerprint(answer),
            answer_encoding="utf-8-lf",
            citations=refs,
            citation_status="partial" if incomplete else "observed" if refs else "not_exposed",
        )
        if not snapshot(state) or (state.get("separatePanel") and not snapshot(state, panel=True)):
            return report("partial", "incomplete_visual_evidence")
        return report("partial" if incomplete else "complete", "unresolved_citations" if incomplete else None)
    except (TimeoutError, RuntimeError, OSError) as exc:
        status = "interrupted" if binding else "uncertain" if reserved.exists() else "blocked"
        return report(status, step + "_" + (failure or type(exc).__name__))
