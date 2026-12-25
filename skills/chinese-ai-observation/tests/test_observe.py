"""Modified from the OpenCLI fixture contrasts listed in ../NOTICE.md."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import observe
from prepare import prepare

QUERY = "Hello world"
ROUTES = {
    "doubao": ("/chat", "/chat/12345"),
    "yuanbao": ("/chat/naQivTmsDa", "/chat/naQivTmsDa/8810aa88-fa24-4726-a82a-adbd3c3ef827"),
    "deepseek": ("/", "/a/chat/s/8810aa88-fa24-4726-a82a-adbd3c3ef827"),
    "qianwen": ("/", "/chat/abc"),
    "kimi": ("/", "/chat/abc"),
}


def page(site, *, answered=False):
    origin = observe.SITES[site].split("/")[2]
    return {
        "surface": "https://" + origin,
        "path": ROUTES[site][int(answered)],
        "editorCount": 1,
        "draft": "",
        "model": "default",
        "search": None,
        "send": None,
        "turns": []
        if not answered
        else [
            {"role": "user", "id": "user1", "text": QUERY},
            {"role": "assistant", "id": "reply1", "parent": "user1", "text": "Answer\n正文", "done": True},
        ],
    }


@pytest.fixture(params=ROUTES)
def site(request):
    return request.param


def test_one_new_pair_even_after_resume(site):
    before = page(site)
    after = page(site, answered=True)
    assert observe.precondition(site, before) is None
    if site == "doubao":
        for stage in ("/chat/local_1234", "/chat/temp_1234"):
            assert observe.bind(site, QUERY, before, {**after, "path": stage}) is None
    binding = observe.bind(site, QUERY, before, after)
    assert binding["user"] == "user1" and binding["path"] == after["path"]
    assert observe.completed(after, binding)
    for key, value in (("path", after["path"] + "b"), ("surface", "https://example.org")):
        assert observe.bind(site, QUERY, before, {**after, key: value}, binding) is None
    for key in ("id", "text"):
        wrong = deepcopy(after)
        wrong["turns"][0][key] = "another"
        assert observe.bind(site, QUERY, before, wrong, binding) is None
    if site == "yuanbao":
        wrong = after["path"].replace("naQivTmsDa", "another-agent")
        assert observe.bind(site, QUERY, before, {**after, "path": wrong}) is None


def test_reject_drafts_stale_interrupted_and_expired(site):
    empty = page(site)
    after = page(site, answered=True)
    for field, value in [
        ("draft", "unrelated draft"),
        ("turns", after["turns"]),
        ("editorCount", 2),
        ("login", True),
        ("challenge", True),
        ("generating", True),
        ("attachments", True),
        ("surface", "https://outside.invalid"),
        ("path", "/account"),
    ]:
        assert observe.precondition(site, {**empty, field: value})
    for flag in ["login", "challenge"]:
        assert observe.bind(site, QUERY, empty, {**after, flag: True}) is None
    assert observe.bind(site, QUERY, after, after) is None
    assert observe.bind(site, QUERY, empty, {**after, "turns": after["turns"][1:]}) is None
    assert observe.bind(site, QUERY, empty, {**after, "turns": after["turns"] * 2}) is None
    binding = observe.bind(site, QUERY, empty, after)
    for field in ["generating", "interrupted", "login", "challenge"]:
        assert not observe.completed({**after, field: True}, binding)
    for delta in [
        {"parent": "previous-user"},
        {"text": QUERY},
        {"text": "思考中…"},
        {"text": ""},
        {"done": False},
        {"text": "正在搜索中..."},
        {"id": "another-answer"},
    ]:
        mismatch = deepcopy(after)
        mismatch["turns"][-1].update(delta)
        assert not observe.completed(mismatch, binding)


def test_named_receipt_blocks_repeated_and_uncertain_sends(site, tmp_path):
    initial = page(site)
    request = {"platform": site, "query": QUERY, "request_id": "test-1"}
    before = observe.claim(tmp_path, request, initial)
    assert before["path"] == initial["path"]
    assert observe.claim(tmp_path, request, initial) is None
    with pytest.raises(ValueError):
        observe.claim(tmp_path, {**request, "query": "replacement"}, initial)
    assert not list(tmp_path.glob("**/*answer*"))


def test_citations_require_proof_and_preserve_occurrences():
    marker = {"marker": "[2]", "context": "visible text [2]", "locator": "p:1"}
    row = {
        "marker": "[2]",
        "url": "https://example.org/a",
        "title": "Title",
        "context": "panel",
        "locator": "row:2",
    }
    listed = {**row, "marker": "[3]", "url": "https://example.org/b"}
    result = observe.citations([marker, marker], [row, listed])
    assert [c["classification"] for c in result] == ["inline_cited", "inline_cited", "listed_source"]
    assert result[0]["url"] == row["url"] and result[0]["context"] == marker["context"]
    for alternatives in ([], [row, {**listed, "marker": "[2]"}]):
        assert observe.citations([marker], alternatives)[0]["classification"] == "unresolved"
    assert observe.citations([], [row])[0]["classification"] == "listed_source"
    assert observe.citations([], []) == []
    for url in ("javascript:void(0)", "https://user:private@example.org", "https://a.org/?token=private"):
        c = observe.citations([{**marker, "url": url}], [])[0]
        assert c["classification"] == "unresolved" and not c.get("url")
        assert "private" not in json.dumps(c)
    assert (
        observe.citations([{**row, "url": "https://example.org/a"}], [])[0]["classification"]
        == "inline_cited"
    )


def test_fingerprint_and_generator():
    assert observe.fingerprint("甲\r\n乙") == hashlib.sha256("甲\n乙".encode()).hexdigest()
    for site in ROUTES:
        program = prepare(site, QUERY, "request-1")
        compile(program, "<browser_exec>", "exec")
        assert observe.SITES[site] in program
    with pytest.raises(ValueError):
        prepare("kimi", QUERY, "../escape")


@pytest.mark.parametrize(
    "flow",
    [
        "expired",
        "challenge",
        "verified",
        "lost",
        "other_chat",
        "other_reply",
        "interrupted",
        "recovered",
        "reopened",
        "complete",
        "review",
        "revised",
        "draft",
        "panel_only",
        "none",
    ],
)
def test_action_has_at_most_one_effect(site, tmp_path, monkeypatch, capsys, flow):
    """Drive the actual skill with a controlled sequence of rendered page states."""
    import base64
    import time

    request = dict(platform=site, query=QUERY, request_id="one", action="collect", collector_sha256="a" * 64)
    if flow in {"recovered", "reopened"}:
        request["action"] = "pause"
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(tmp_path))
    run = observe.observe
    elapsed, sends, typed = [], [], []
    monkeypatch.setattr(time, "monotonic", lambda: sum(elapsed))
    monkeypatch.setattr(time, "sleep", elapsed.append)
    marker = {"marker": "[1]", "context": "Answer [1]", "locator": "m:0", "url": "https://example.org/"}
    available = page(site)
    final = {
        **page(site, answered=True),
        "panelUnavailable": False,
        "markers": [marker],
        "panel": [],
        "clip": {"x": 0, "y": 0, "width": 100, "height": 50, "scale": 1},
    }
    if flow == "none":
        final.update(markers=[])
    if flow == "panel_only":
        final.update(markers=[], panel=[marker])

    reopened = []
    observed = []

    def cdp(method, **params):
        if method == "Page.bringToFront":
            return {}
        if method == "Page.navigate":
            reopened.append(params["url"])
            return {}
        if method == "Input.insertText":
            typed.append(params["text"])
            return {}
        if method == "Page.captureScreenshot":
            return {"data": base64.b64encode(b"fixture").decode()}
        assert method == "Runtime.evaluate"
        expr = params["expression"]
        if expr == "location.href":
            value = "https://" + observe.SITES[site].split("/")[2] + available["path"]
            if flow == "reopened" and sends:
                value = "about:blank"
        elif flow == "reopened" and sends and request["action"] == "resume" and len(reopened) < 2:
            value = {**final, "turns": []}
            reopened.append("hydrating")
        elif sends:
            value = {**final}
            if flow == "other_reply":
                if not observed:
                    value.update(turns=final["turns"][:1])
                elif len(observed) == 1:
                    value.update(interrupted=True)
                else:
                    value.update(turns=[final["turns"][0], dict(final["turns"][1], id="different")])
                observed.append(value)
            if flow == "interrupted":
                value.update(interrupted=True)
            if flow == "lost":
                value = available
            if flow == "expired":
                value = {"login": True}
            if flow == "challenge" or (flow == "verified" and not observed):
                value = {"challenge": True}
                observed.append(value)
        elif '"ready"' in expr:
            value = {**available, "send": {"x": 10, "y": 5}, "draft": QUERY}
            if flow == "draft" and request["action"] == "collect":
                value["send"] = None
        elif flow == "draft" and request["action"] == "finish_draft":
            value = {**available, "draft": QUERY}
        else:
            value = {**available, "focused": True}
        return {"result": {"value": value}}

    def click(x, y):
        sends.append((x, y))
        if flow in {"lost", "other_chat"}:
            raise TimeoutError()

    def call():
        run(request, "reader", cdp, click)
        return json.loads(capsys.readouterr().out)

    first = call()
    assert (
        first["observation_sha256"]
        == hashlib.sha256((tmp_path / first["observation"]).read_bytes()).hexdigest()
    )
    if flow == "draft":
        assert first["reason"] == "send_control_unavailable" and not sends
        request["action"] = "finish_draft"
        first = call()
    assert typed == [QUERY] and sends == [(10, 5)]
    request["action"] = (
        "resume"
        if flow in {"recovered", "reopened"}
        else "review"
        if flow in {"review", "revised"}
        else "collect"
    )
    if flow == "review":
        final["markers"][0]["title"] = "Observed title"
    if flow == "revised":
        final["turns"][-1]["text"] = "Finished answer"
    second = call()
    if flow == "other_reply":
        assert first["status"] == "interrupted" and second["status"] == "uncertain"
        assert second["reason"] == "turn_binding_failed"
        assert not list(tmp_path.glob("*/observation.txt"))
        assert sends == [(10, 5)]
        return
    if flow == "revised":
        original = json.loads((tmp_path / first["observation"]).read_text())
        assert original["answer"] == "Answer\n正文"
        assert second["answer_changed"] and second["status"] == "complete"
        assert json.loads((tmp_path / second["observation"]).read_text())["answer"] == "Finished answer"
        request["action"] = "resume"
        assert call()["answer_sha256"] == second["answer_sha256"]
        assert typed == [QUERY] and sends == [(10, 5)]
        return
    if flow == "review":
        assert first["observation"] != second["observation"]
        assert (
            json.loads((tmp_path / second["observation"]).read_text())["prior_observation_sha256"]
            == hashlib.sha256((tmp_path / first["observation"]).read_bytes()).hexdigest()
        )
    if flow == "reopened":
        assert reopened == [available["surface"] + final["path"], "hydrating"]
    assert typed == [QUERY] and sends == [(10, 5)]
    if flow in {"expired", "challenge", "lost", "interrupted", "other_chat"}:
        assert (
            first["status"]
            == second["status"]
            == {
                "expired": "blocked",
                "challenge": "blocked",
                "lost": "uncertain",
                "interrupted": "interrupted",
                "other_chat": "uncertain",
            }[flow]
        )
        assert not list(tmp_path.glob("*/observation.txt"))
    else:
        if flow in {"recovered", "reopened"}:
            assert first["status"] == "interrupted"
        assert second["status"] == "complete"
        data = json.loads((tmp_path / second["observation"]).read_text())
        assert data["answer"] == "Answer\n正文"
        assert data["answer_sha256"] == observe.fingerprint(data["answer"])
        assert data["turn_sha256"] == observe.fingerprint("\n".join(data[k] for k in ("conversation", "user_turn", "assistant_turn")))
        if flow == "verified":
            assert data["verification_seen_at"].endswith("+00:00")
            assert not reopened
        if flow == "none":
            assert data["citation_status"] == "not_exposed" and not data["citations"]
        else:
            assert data["citations"][0]["classification"] == (
                "listed_source" if flow == "panel_only" else "inline_cited"
            )
        assert data["observed_at"].endswith("+00:00") and len(data["evidence"]) == 1


def test_displayed_text_fragments_preserve_exact_addresses_and_panel_association():
    url = "https://example.org/a?lang=zh"
    ref = {"marker": "Museum", "url": url + "#:~:text=hours", "context": "Official hours", "locator": "p:1"}
    row = {"marker": "", "title": "Museum hours", "url": url, "context": "listing", "locator": "panel:0"}
    first, second = observe.citations([ref, {**ref, "url": url + "#:~:text=entrance"}], [row])
    assert first["url"] == ref["url"] and first["source_url"] == row["url"]
    assert first["source_context"] == "listing" and first["title"] == "Museum hours"
    assert second["classification"] == "inline_cited" and first["source_locator"] == second["source_locator"]
    for target in (url + "#other", url + "#/route", url.replace("zh", "en") + "#:~:text=hours"):
        citation, listing = observe.citations([{**ref, "url": target}], [row])
        assert "source_locator" not in citation and listing["classification"] == "listed_source"


def test_numbered_visible_title_can_be_attributed_without_fabricating_a_link():
    mark = {"marker": "4", "context": "Opening hours", "locator": "m:0"}
    panel = {
        "marker": "4",
        "title": "Opening notice",
        "context": "4 Opening notice, Museum",
        "source": "Museum",
        "url": "",
        "locator": "panel:3",
    }
    listed = {**panel, "marker": "6", "title": "Other page", "locator": "panel:5"}
    linked, other = observe.citations([mark], [panel, listed])
    assert linked["classification"] == "inline_cited" and linked["source_locator"] == "panel:3"
    assert other["classification"] == "listed_source"
    for item in (linked, other):
        assert item["url"] is None and item["url_status"] == "not_exposed"
    for bad in (
        {**panel, "source": ""},
        {**panel, "title": ""},
        {**panel, "url": "https://example.org/?token=private"},
    ):
        assert observe.citations([mark], [bad])[0]["classification"] == "unresolved"
    ambiguous = observe.citations([mark], [panel, {**listed, "marker": "4"}])
    assert ambiguous[0]["classification"] == "unresolved"


def test_yuanbao_visible_icon_can_bind_multiple_exact_cards():
    icon = dict(badge=0, marker="", locator="body:0:marker:0", context="Hours")
    card = dict(title="Service", source="Museum", context="Museum\nService\nHours", url="")
    alt = dict(title="Visitor", source="Museum", context="Museum\nVisitor\nBook", url="")
    rest = dict(card, context="Museum\nService\nDifferent")
    panel = [dict(c, locator=f"panel:{i}") for i, c in enumerate([card, alt, rest])]
    direct = dict(
        url="https://example.org/", url_origin="displayed_text", context="open", locator="body:0:marker:1"
    )
    refs = observe.citations([icon, direct], panel, {0: [card, alt]})
    assert [c["classification"] for c in refs] == ["inline_cited"] * 3 + ["listed_source"]
    assert [c["source_locator"] for c in refs[:2]] == ["panel:0", "panel:1"]
    assert [c["locator"] for c in refs[:2]] == [icon["locator"] + ":card:0", icon["locator"] + ":card:1"]
    assert all(c["marker_type"] == "source_icon" and c["url_status"] == "not_exposed" for c in refs[:2])
    assert refs[2]["url_origin"] == "displayed_text"
    assert refs[3]["context"] == rest["context"]
    for wrong in ({}, {0: []}, {0: [dict(card, source="Other")]}, {0: [dict(card, context="different")]}):
        refs = observe.citations([icon], panel, wrong)
        assert refs[0]["classification"] == "unresolved" and len(refs) == 4
    duplicate = dict(panel[0], locator="panel:3")
    assert observe.citations([icon], [*panel, duplicate], {0: [card]})[0]["classification"] == "unresolved"


def test_owner_turn_is_read_only_and_pinned_to_route_and_both_messages(tmp_path, monkeypatch, capsys):
    import base64
    import time

    site = "doubao"
    final = {
        **page(site, answered=True),
        "markers": [],
        "panel": [],
        "panelUnavailable": False,
        "clip": {"x": 1, "y": 1, "width": 140, "height": 60, "scale": 1},
    }
    pin = observe.fingerprint("/chat/12345\nuser1\nreply1")
    request = dict(
        request_id="owner",
        platform=site,
        action="read_turn",
        query=QUERY,
        turn_sha256=pin,
        collector_sha256="a" * 64,
    )
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(time, "sleep", lambda _: None)
    counter = iter(range(2000))
    monkeypatch.setattr(time, "monotonic", lambda: next(counter))

    def cdp(method, **params):
        if method == "Page.bringToFront":
            return {}
        if method == "Page.captureScreenshot":
            return {"data": base64.b64encode(b"image").decode()}
        assert method == "Runtime.evaluate"
        assert "reader" in params["expression"]
        return {"result": {"value": final}}

    def run():
        observe.observe(request, "reader", cdp, lambda *_: pytest.fail("Unexpected click"))
        return json.loads(capsys.readouterr().out)

    assert run()["submission"] == "owner_submitted"
    saved = json.loads((tmp_path / "observation-owner" / "observation.txt").read_text())
    assert saved["turn_sha256"] == pin and saved["answer"] == "Answer\n正文"
    assert saved["submission"] == "owner_submitted"
    assert run()["submission"] == "owner_submitted"
    for idx, wrong in enumerate(
        ("/chat/6789\nuser1\nreply1", "/chat/12345\nanother\nreply1", "/chat/12345\nuser1\nprevious")
    ):
        request.update(request_id=f"owner-{idx}", turn_sha256=observe.fingerprint(wrong))
        bad = run()
        assert bad["status"] == "blocked" and bad["submission"] == "not_sent"
    assert not list(tmp_path.glob("*/submission.json"))
    assert not list(tmp_path.glob("*/binding.json"))
    for action, platform, arg in (
        ("read_turn", "doubao", ""),
        ("collect", "doubao", pin),
        ("read_turn", "kimi", pin),
    ):
        with pytest.raises(ValueError):
            prepare(platform, QUERY, "read", action=action, turn_sha256=arg)
    compile(prepare(site, QUERY, "owner", action="read_turn", turn_sha256=pin), "<read_turn>", "exec")


def test_doubao_stream_position_is_pending_until_a_real_message_id():
    before = page("doubao")
    after = page("doubao", answered=True)
    pending = deepcopy(after)
    pending["turns"][1]["id"] = "assistant:position-1"
    first = observe.bind("doubao", QUERY, before, pending)
    assert first == {"path": "/chat/12345", "user": "user1", "assistant": None}
    assert not observe.completed(pending, first)
    final = observe.bind("doubao", QUERY, before, after, first)
    assert observe.completed(after, final)
    assert observe.bind("doubao", QUERY, before, pending, final) is None
    changed = deepcopy(after)
    changed["turns"][1]["id"] = "different"
    assert observe.bind("doubao", QUERY, before, changed, final) is None
    pending["turns"][0]["id"] = "user:position-0"
    assert observe.bind("doubao", QUERY, before, pending) is None


def test_doubao_pair_pin_cannot_supply_a_missing_checkpoint_identity():
    before = page("doubao")
    final = page("doubao", answered=True)
    binding = observe.bind("doubao", QUERY, before, final)
    pin = observe.pair_digest(binding)
    for field in ("path", "user"):
        damaged = dict(binding, **{field: ""})
        assert observe.bind("doubao", QUERY, before, final, damaged, turn_sha256=pin) is None


def test_doubao_provisional_checkpoint_needs_original_pair_to_resume(tmp_path, monkeypatch, capsys):
    import base64
    import time

    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(time, "sleep", lambda _: None)
    monkeypatch.setattr(time, "monotonic", lambda counter=iter(range(2000)): next(counter))
    directory = tmp_path / "observation-registered"
    directory.mkdir()
    request = dict(
        platform="doubao", action="resume", query=QUERY, request_id="registered", collector_sha256="c" * 64
    )
    observe.claim(directory, request, page("doubao"))
    checkpoint = directory / "binding.json"
    original = dict(path="/chat/12345", user="user1", assistant="assistant:position-1")
    checkpoint.write_text(json.dumps(original))
    reservation = (directory / "submission.json").read_bytes()
    final = dict(
        page("doubao", answered=True),
        markers=[],
        panel=[],
        panelUnavailable=False,
        clip=dict(x=2, y=2, width=160, height=56, scale=1),
    )
    pair = observe.fingerprint("/chat/12345\nuser1\nreply1")

    def cdp(method, **params):
        if method == "Page.bringToFront":
            return {}
        if method == "Page.captureScreenshot":
            return {"data": base64.b64encode(b"image").decode()}
        assert method == "Runtime.evaluate"
        return {
            "result": {
                "value": "https://www.doubao.com/chat/12345"
                if params["expression"] == "location.href"
                else final
            }
        }

    def run():
        observe.observe(request, "reader", cdp, lambda *_: pytest.fail("Unexpected click"))
        return json.loads(capsys.readouterr().out)

    assert run()["status"] == "uncertain"
    request.update(turn_sha256="f" * 64)
    assert run()["status"] == "uncertain"
    request.update(turn_sha256=pair)
    for missing in ("user", "path", "assistant"):
        checkpoint.write_text(json.dumps({key: value for key, value in original.items() if key != missing}))
        with pytest.raises(ValueError, match="Incomplete turn checkpoint"):
            run()
    for changed in ({"path": "/chat/other"}, {"user": "other"}, {"assistant": "real-reply"}):
        checkpoint.write_text(json.dumps(original | changed))
        assert run()["status"] == "uncertain"
    checkpoint.write_text(json.dumps(original))
    assert run()["status"] == "complete"
    item = json.loads((directory / "observation.txt").read_bytes())
    assert item["submission"] == "confirmed" and item["turn_sha256"] == pair
    assert json.loads(checkpoint.read_bytes()) == original
    assert (directory / "submission.json").read_bytes() == reservation
    assert run()["submission"] == "retained"
    request.update(turn_sha256="e" * 64)
    with pytest.raises(ValueError):
        run()
    assert pair in prepare("doubao", QUERY, "registered", action="resume", turn_sha256=pair)
    for action, site in (("collect", "doubao"), ("resume", "kimi"), ("pause", "doubao")):
        with pytest.raises(ValueError):
            prepare(site, QUERY, "registered", action=action, turn_sha256=pair)


def test_visible_redirect_destination_must_match_the_displayed_link():
    marker = dict(
        marker="https://example.org/a",
        title="Museum",
        locator="body:0",
        context="Official",
        url="https://link.wtturl.cn/?target=https%3A%2F%2Fexample.org%2Fa&scene=12",
    )
    (citation,) = observe.citations([marker], [])
    assert citation["url"] == marker["url"] and citation["displayed_url"] == marker["marker"]
    for bad in (
        marker["url"].replace("example.org", "other.org"),
        marker["url"] + "&target=https://other.org",
        marker["url"].replace("link.wtturl.cn", "other.org"),
    ):
        (item,) = observe.citations([{**marker, "url": bad}], [])
        assert "displayed_url" not in item


def test_doubao_copy_link_requires_the_hovered_source_not_a_reused_publisher_label():
    mark = dict(marker="Museum", locator="p:1", context="Hours", badge=0, badge_kind="source_label")
    card = dict(
        title="Opening hours",
        source="Museum",
        context="Museum\nOpening hours",
        url="https://example.org/hours",
    )
    (ref,) = observe.citations([mark], [], {0: [card]})
    assert ref["classification"] == "inline_cited" and ref["url_origin"] == "copy_link"
    assert ref["title"] == "Opening hours" and ref["source_context"] == card["context"]
    for invalid in ({}, {0: [dict(card, source="Another")]}, {0: [dict(card, title="")]}):
        (bad,) = observe.citations([mark], [], invalid)
        assert bad["classification"] == "unresolved" and not bad["url"]
    (restricted,) = observe.citations(
        [mark], [], {0: [dict(card, url="https://example.org/?token=withheld")]}
    )
    assert restricted["classification"] == "inline_cited" and restricted["url_status"] == "withheld"
    assert not restricted["url"] and "token=" not in json.dumps(restricted)
