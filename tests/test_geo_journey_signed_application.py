"""Port of retained GEO signed observation fixture, scoped to exact packaged API; no model or browser dispatch."""
import json
from pathlib import Path
import pytest

def test_geo_release_signed_snapshot_cold_read(tmp_path, monkeypatch):
    sample = "doubao-agent"
    """Use retained synthetic observation receipts and a signed fixture installation, not a native installer or live observation claim."""
    import asyncio
    import hashlib
    import secrets
    from dataclasses import replace

    import httpx

    from tests.test_signed_browser_harness import _artifact_root, _signed_session
    import importlib
    import shutil
    import runpy
    import yaml
    from agents.webapi import system_skill_service as owner
    from agents.webapi.plugin_extensions import _application_api

    platform = tmp_path / "platform"
    platform.mkdir()
    monkeypatch.setenv("SEMANTIER_LOCAL_STATE_DIR", str(platform))
    monkeypatch.setenv("SEMANTIER_WORKSPACES_ROOT", str(tmp_path / "workspaces"))
    monkeypatch.setenv("SEMANTIER_AUTH_DB_PATH", str(platform / "auth.db"))
    monkeypatch.setenv("HERMES_HOME", str(platform))
    from agents.auth_db import is_postgresql
    from agents.auth_session import SESSION_SECRET_ENV
    from agents.hermes_embedded_api import get_embedded_hermes_api_service
    from apps.combined import create_app

    assert not is_postgresql()
    monkeypatch.setenv(SESSION_SECRET_ENV, secrets.token_urlsafe(40))
    config = {"browser": {"backend": "browser-use"}}
    (platform / "config.yaml").write_text(json.dumps(config))
    creds = [
        {
            "login": "browser-" + secrets.token_hex(5),
            "password": secrets.token_urlsafe(18),
        }
        for _ in range(2)
    ]

    source_root = Path(__file__).resolve().parents[1]
    staged = tmp_path / "publisher"
    runpy.run_path(str(source_root / "scripts/stage_application_releases.py"))["stage"](source_root, staged)
    shutil.copytree(source_root / "marketplace", staged / "marketplace")
    shutil.copytree(source_root / "plugins/geo_journey", staged / "plugins/geo_journey")
    monkeypatch.setattr(owner, "_repo_local_marketplace_root", lambda: staged)
    row = next(r for r in json.loads((staged / "marketplace/index.json").read_text())["skills"] if r["name"] == "geo_journey")
    current_release = {k: row[k] for k in ("id", "source", "path", "version", "package_ref", "content_hash")}
    source = staged / "releases" / current_release["package_ref"] / row["path"]
    _application_api(source, row["name"], current_release["content_hash"])
    namespace = "_semantier_application_" + current_release["content_hash"].removeprefix("sha256:") + ".dashboard"
    browser_observation = importlib.import_module(namespace + ".browser_observation")
    geo_review = importlib.import_module(namespace + ".geo_review")
    geo_routes = importlib.import_module(namespace + ".geo_routes")
    publish_observation = browser_observation.publish_observation
    reopen_observation = browser_observation.reopen_observation

    def sha(data):
        return hashlib.sha256(data).hexdigest()

    async def exercise():
        service = get_embedded_hermes_api_service()

        def client():
            return httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:5173"
            )

        try:
            app = create_app()
            async with client() as first, client() as second:
                actor, external, session = await _signed_session(
                    first, creds[0], config
                )
                other, _, foreign_session = await _signed_session(
                    second, creds[1], config
                )
                directory = _artifact_root(actor, session) / "observation-first"
                directory.mkdir(parents=True)
                answer = "Answer\n回答"
                import io
                from PIL import Image

                def png(color):
                    stream = io.BytesIO()
                    Image.new("RGB", (2, 2), color).save(stream, "PNG")
                    return stream.getvalue()

                image = png("blue")
                filename = "visible-" + sha(image) + ".png"
                (directory / filename).write_bytes(image)
                data = dict(
                    platform="kimi",
                    turn_sha256=sha(b"/chat/abc\nuser:1\nassistant:2"),
                    request_id="first",
                    query="Hello",
                    conversation="/chat/abc",
                    product_surface="https://www.kimi.com/",
                    user_turn="user:1",
                    assistant_turn="assistant:2",
                    answer=answer,
                    answer_encoding="utf-8-lf",
                    answer_sha256=sha(answer.encode()),
                    collector_sha256="c" * 64,
                    observed_at="2026-12-23T00:00:00+00:00",
                    submission="confirmed",
                    status="complete",
                    citation_status="not_exposed",
                    citations=[],
                    evidence=[dict(file=filename, sha256=sha(image), bytes=len(image))],
                )
                if sample.startswith("doubao"):
                    data.update(
                        platform="doubao",
                        product_surface="https://www.doubao.com/chat",
                        submission="owner_submitted"
                        if sample == "doubao-owner"
                        else "confirmed",
                        turn_sha256=sha(b"/chat/abc\nuser:1\nassistant:2"),
                    )
                raw = json.dumps(data, ensure_ascii=False).encode()
                record = directory / "observation.txt"
                record.write_bytes(raw)
                result = dict(
                    status="complete",
                    submission=data["submission"],
                    observation="observation-first/observation.txt",
                    answer_sha256=data["answer_sha256"],
                    observation_sha256=sha(raw),
                )
                inspection = dict(
                    status="located",
                    visible=answer,
                    hasQuery=True,
                    links=[],
                    sources=[],
                    host="www.kimi.com",
                    visibleAnswer=answer,
                    turn_sha256=data["turn_sha256"],
                    query_sha256=sha(data["query"].encode()),
                    conversation_sha256=sha(data["conversation"].encode()),
                    checked_at=data["observed_at"],
                )

                if sample.startswith("doubao"):
                    extra = png("white")
                    extra_name = "inspection-" + sha(extra) + ".png"
                    (directory / extra_name).write_bytes(extra)
                    inspection.update(
                        host="www.doubao.com",
                        turn_sha256=data["turn_sha256"],
                        visibleAnswer=answer,
                        badges=[{"image": extra_name}],
                    )

                def store_witness(fields):
                    witness = json.dumps(fields).encode()
                    name = "inspection-" + sha(witness) + ".txt"
                    (directory / name).write_bytes(witness)
                    return name, witness

                name, witness = store_witness(inspection)

                # Signed project owner, with no browser submissions or grants.
                project_sample = sample == "doubao-agent"
                if project_sample:
                    headers = {
                        "origin": str(first.base_url).rstrip("/"),
                        "x-semantier-csrf": "1",
                        "x-semantier-user-id": actor.user_id,
                        "x-semantier-organization-id": actor.organization_id,
                        "x-semantier-workspace-id": actor.workspace_id,
                    }

                    # Fixture admission only: real signed owner and exact package bytes,
                    # separately from the ordinary native install/lifecycle gate.
                    approved, _ = owner._application_source(row, current_release, actor)
                    dest = actor.hermes_home / row["path"]
                    shutil.copytree(approved, dest)
                    cfg = yaml.safe_load((actor.hermes_home / "config.yaml").read_text()) or {}
                    cfg.setdefault("plugins", {})["enabled"] = [row["name"]]
                    (actor.hermes_home / "config.yaml").write_text(yaml.safe_dump(cfg))
                    owner._record_repo_local_plugin_install(target_home=actor.hermes_home,
                        plugin_name=row["name"], source_dir=approved, identifier=row["id"], package_path=row["path"],
                        release=current_release, application_scope={"workspace_id": actor.workspace_id, "organization_id": actor.organization_id})
                    owner.persist_runtime_config_to_workspace_db(workspace_id=actor.workspace_id, target_home=actor.hermes_home)
                    generation = owner.installed_application(actor, row["name"])[1]["generation"]
                    headers.update({"x-semantier-application": row["name"], "x-semantier-installation": generation})
                    assert (await first.get("/system/plugins/geo_journey/ui-module/" + owner.installed_application(actor, row["name"])[1]["sha256"])).status_code == 200

                    async def project_post(path, body):
                        resp = await first.post(
                            "/api/workspace/projects" + path, json=body, headers=headers
                        )
                        assert resp.status_code == 200, (
                            path,
                            resp.status_code,
                            resp.text[:100],
                        )
                        return resp.json()

                    project = (
                        await project_post("", {"name": "GEO observation test"})
                    )["logical_project_id"]
                    (Path(actor.workspace_root) / "review").mkdir()
                    await project_post(
                        f"/{project}/binding",
                        {"relative_root": "review", "expected_revision": 0},
                    )
                    binding = await project_post(
                        f"/{project}/tasks/{external}",
                        {"expected_revision": 0, "project_binding_revision": 1},
                    )
                    freeze_question = geo_review.freeze_question

                    brief = json.dumps(
                        {
                            "platform": "doubao",
                            "query": "Hello",
                            "cohort": "intent",
                            "alias": "回答",
                            "positioning": "Synthetic test reference",
                        }
                    ).encode()
                    source = Path(actor.workspace_root) / "review" / "brief.txt"
                    source.write_bytes(brief)
                    with pytest.raises(ValueError):
                        freeze_question(actor, binding, "first", "brief.txt", "0" * 64)
                    freeze_question(actor, binding, "first", "brief.txt", sha(brief))
                    source.unlink()
                    path = "/api/plugins/geo_journey/v1/geo.read/observations"
                    params = dict(
                        project=project,
                        session=external,
                        revision="1",
                        task_revision=str(binding["revision"]),
                    )
                    response = await first.get(path, params=params, headers=headers)
                    assert response.status_code == 200, response.text[:120]
                    assert response.json()["observations"] == []

                def publish(**changes):
                    return publish_observation(
                        actor,
                        session,
                        request_id="first",
                        query="Hello",
                        platform=data["platform"],
                        call=("read", result | changes),
                        inspection=("verify", {"inspection": name}),
                        **({"project_task": binding} if project_sample else {}),
                    )

                with pytest.raises(ValueError):
                    publish(observation="../observation.txt")
                with pytest.raises(ValueError):
                    publish(observation_sha256="1" * 64)
                with pytest.raises(ValueError):
                    publish(answer_sha256="2" * 64)
                for change in (
                    {"host": "example.invalid"},
                    {"query_sha256": "0" * 64},
                    {"conversation_sha256": "f" * 64},
                    {"visible": "previous turn"},
                    {"turn_sha256": "9" * 64},
                    {"visible": answer + " still streaming"},
                    {"hasQuery": False},
                    {"links": [{"to": "https://example.org/"}]},
                    {"sources": [{"to": None, "label": "panel only"}]},
                    {"checked_at": "2026-12-23T00:00:00"},
                    {"status": "not_located"},
                ):
                    name, _ = store_witness(inspection | change)
                    with pytest.raises(ValueError, match="Independent"):
                        publish()
                if sample.startswith("doubao"):
                    for change in (
                        {"turn_sha256": "9" * 64},
                        {"visibleAnswer": "stale"},
                    ):
                        name, _ = store_witness(inspection | change)
                        with pytest.raises(ValueError, match="Independent"):
                            publish()
                name, witness = store_witness(inspection)
                with pytest.raises(ValueError):
                    publish(submission="uncertain")
                pin = publish()
                assert pin == publish()
                if project_sample:
                    version = (await first.get(path, params=params, headers=headers)).json()["version"]
                    command = {
                        "version": version,
                        "selected": sha(raw),
                        "decision": "draft",
                        "channel": "website",
                        "note": "Internal review only 🙂 [proposed](https://unverified.invalid)",
                    }
                    target = "/api/plugins/geo_journey/v1/geo.review/reviews"

                    headers.update(
                        {
                            "x-semantier-application": row["name"],
                            "x-semantier-installation": generation,
                        }
                    )

                    async def review(**changes):
                        return await first.post(
                            target,
                            params=params,
                            json=command | changes,
                            headers=headers,
                        )

                    assert (await review(decision="publish")).status_code == 422
                    assert (await review(version="0" * 64)).status_code == 409
                    assert (await review(selected="0" * 64)).status_code == 409
                    # Change the evidence snapshot after document staging at
                    # the append boundary. No stale receipt may be committed.

                    original_append = geo_review.append_workspace_session_trajectory
                    original_pins = geo_routes._pins

                    def racing_append(*args, **kwargs):
                        monkeypatch.setattr(
                            geo_routes,
                            "_pins",
                            lambda *a: [*original_pins(*a), {"new": True}],
                        )
                        return original_append(*args, **kwargs)

                    monkeypatch.setattr(
                        geo_review, "append_workspace_session_trajectory", racing_append
                    )
                    assert (await review(note="Concurrent")).status_code == 409
                    monkeypatch.setattr(
                        geo_review,
                        "append_workspace_session_trajectory",
                        original_append,
                    )
                    monkeypatch.setattr(geo_routes, "_pins", original_pins)
                    assert geo_review.reviews(actor, session, binding) == []
                    saved = await review()
                    assert saved.status_code == 200, saved.text[:150]
                    assert saved.json() == (await review()).json()
                    documents = saved.json()["documents"]
                    assert [x["kind"] for x in documents] == ["report", "draft"]
                    file_path = "/api/plugins/geo_journey/v1/geo.read/reviews/" + documents[1]["sha256"]
                    assert (await second.get(file_path, params=params, headers=headers)).status_code in (
                        403,
                        404,
                        409,
                    )
                    assert (await review(note="Revised note")).status_code == 200
                    paused = await review(decision="observe", channel=None, note="")
                    assert [x["kind"] for x in paused.json()["documents"]] == ["report"]
                    assert (await second.get(path, params=params, headers=headers)).status_code in (
                        403,
                        404,
                        409,
                    )
                    assert (
                        await first.get(path, params=params | {"task_revision": "2"}, headers=headers)
                    ).status_code == 409
                    assert (
                        await first.get(path, params=params | {"revision": "2"}, headers=headers)
                    ).status_code == 409
                    assert (
                        await first.get(path, params=params | {"brand": "arbitrary"}, headers=headers)
                    ).status_code == 400
                with pytest.raises(PermissionError):
                    reopen_observation(
                        replace(actor, authenticated=False), session, pin
                    )
                with pytest.raises(PermissionError):
                    reopen_observation(other, foreign_session, pin)
            await service.shutdown()
            app = create_app()
            async with client() as fresh:
                actor, _, session = await _signed_session(
                    fresh, creds[0], config, existing=external
                )
                assert reopen_observation(actor, session, pin) == (raw, witness)
                if project_sample:
                    response = await fresh.get(path, params=params, headers=headers)
                    assert response.status_code == 200, response.text[:120]
                    assert response.headers["cache-control"] == "private, no-store"
                    (observed,) = response.json()["observations"]
                    catalog = await fresh.get(
                        "/api/plugins/geo_journey/v1/geo.read/cases", params={"project": project, "revision": 1}, headers=headers
                    )
                    assert catalog.status_code == 200, catalog.text[:100]
                    (entry,) = catalog.json()["cases"]
                    assert entry["binding"] == binding
                    assert entry["version"] == response.json()["version"]
                    assert entry["label"] and "answer" not in entry
                    history = response.json()["reviews"]
                    assert len(history) == 3 and history[0] == saved.json()
                    old = await fresh.get(file_path, params=params, headers=headers)
                    assert (
                        old.status_code == 200
                        and sha(old.content) == documents[1]["sha256"]
                    )
                    assert old.headers["content-type"].startswith("text/markdown")
                    assert (
                        "Internal review only" in old.text
                        and "Revised note" not in old.text
                    )
                    assert documents[0]["sha256"] in old.text
                    assert observed["answer"] == answer
                    assert observed["answer_sha256"] == sha(answer.encode())
                    assert observed["inspection_sha256"] == sha(witness)
                    assert observed["observation_sha256"] == sha(raw)
                    assert observed["citation_status"] == "not_exposed"
                    assert "byte_owner_ref" not in response.text
                with pytest.raises(ValueError):
                    reopen_observation(actor, session, pin | {"tool_call_id": "forged"})
                if sample.startswith("doubao"):
                    (directory / extra_name).unlink()
                    assert extra_name in pin["images"]
                (directory / filename).unlink()
                (directory / filename).symlink_to(record)
                assert reopen_observation(actor, session, pin) == (raw, witness)
                assert filename in pin["images"]
                if project_sample:
                    assert (await fresh.get(path, params=params, headers=headers)).status_code == 200
                with pytest.raises((OSError, ValueError)):
                    publish()
                for member in [*pin["images"].values(), pin["inspection"]]:
                    blob = actor.workspace_root / member["byte_owner_ref"]
                    original = blob.read_bytes()
                    blob.write_bytes(bytes([original[0] ^ 1]) + original[1:])
                    with pytest.raises(ValueError):
                        reopen_observation(actor, session, pin)
                    if project_sample:
                        denied = await fresh.get(path, params=params, headers=headers)
                        assert denied.status_code == 409 and answer not in denied.text
                    blob.write_bytes(original)
        finally:
            await service.shutdown()

    asyncio.run(exercise())
