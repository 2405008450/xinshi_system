from __future__ import annotations

import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jose import jwt

from ai_translation_platform_client import AITranslationPlatformClient
from database import get_db
from routers import translation_ai_sync
from routers.auth import get_current_user, require_module_access
from translation_ai_sync_sso import (
    SsoActor,
    XINSHI_SSO_AUDIENCE,
    XINSHI_SSO_ISSUER,
    build_sso_launch_url,
    issue_sso_ticket,
    normalize_redirect_path,
)

TEST_SSO_SECRET = "test-xinshi-sso-shared-secret-32-bytes-minimum"


def test_issue_sso_ticket_and_redirect_sanitization():
    actor = SsoActor(user_id=str(uuid4()), username="alice", full_name="爱丽丝", is_admin=True)
    ticket = issue_sso_ticket(actor, purpose="browser_sso", secret=TEST_SSO_SECRET, ttl_seconds=60)
    claims = jwt.decode(
        ticket,
        TEST_SSO_SECRET,
        algorithms=["HS256"],
        audience=XINSHI_SSO_AUDIENCE,
        issuer=XINSHI_SSO_ISSUER,
    )
    assert claims["sub"] == actor.user_id
    assert claims["username"] == "alice"
    assert claims["full_name"] == "爱丽丝"
    assert claims["is_admin"] is True
    assert claims["purpose"] == "browser_sso"
    assert claims["jti"]
    assert 15 <= claims["exp"] - claims["iat"] <= 60

    url = build_sso_launch_url("http://43.132.156.72/", ticket, "/projects/123")
    assert url.startswith("http://43.132.156.72/sso-callback#ticket=")
    assert "&redirect=/projects/123" in url

    assert normalize_redirect_path(None, "proj-1") == "/projects/proj-1"
    assert normalize_redirect_path("/projects") == "/projects"
    for bad in ("https://evil.example/x", "//evil.example/x", "/\\evil.example", "javascript:alert(1)"):
        with pytest.raises(ValueError):
            normalize_redirect_path(bad)


def test_client_actor_token_exchange_cache_and_401_retry():
    exchanges = []
    project_auth_headers = []
    expired_once = {"done": False}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/auth/sso/exchange":
            body = json.loads(request.content.decode("utf-8"))
            claims = jwt.decode(
                body["ticket"],
                TEST_SSO_SECRET,
                algorithms=["HS256"],
                audience=XINSHI_SSO_AUDIENCE,
                issuer=XINSHI_SSO_ISSUER,
            )
            exchanges.append(claims)
            return httpx.Response(200, json={"access_token": f"tok-{claims['username']}-{len(exchanges)}"})
        if request.url.path == "/api/projects":
            auth = request.headers.get("Authorization")
            project_auth_headers.append(auth)
            if auth == "Bearer tok-alice-1" and not expired_once["done"]:
                expired_once["done"] = True
                return httpx.Response(401, json={"detail": "expired"})
            return httpx.Response(200, json={"items": []})
        return httpx.Response(404)

    client = AITranslationPlatformClient(
        base_url="http://ai.local",
        sso_secret=TEST_SSO_SECRET,
        transport=httpx.MockTransport(handler),
    )
    alice = SsoActor(user_id=str(uuid4()), username="alice", full_name="爱丽丝", is_admin=False)
    bob = SsoActor(user_id=str(uuid4()), username="bob", full_name="鲍勃", is_admin=True)

    # alice 首次请求触发换票 -> 模拟 401 -> 自动重新换票重试成功
    client.with_actor(alice).list_projects()
    # alice 第二次命中缓存，不再换票
    client.with_actor(alice).list_projects()
    # bob 使用独立缓存，单独换票
    client.with_actor(bob).list_projects()

    assert len(exchanges) == 3
    assert [c["username"] for c in exchanges] == ["alice", "alice", "bob"]
    assert exchanges[0]["jti"] != exchanges[1]["jti"]
    assert project_auth_headers == [
        "Bearer tok-alice-1",
        "Bearer tok-alice-2",
        "Bearer tok-alice-2",
        "Bearer tok-bob-3",
    ]
    client.close()


def test_sso_launch_endpoint_enabled_and_fallback(monkeypatch):
    app = FastAPI()
    app.include_router(translation_ai_sync.router)
    fake_user = SimpleNamespace(id=uuid4(), username="staff01", full_name="测试专员")

    class _DummyDB:
        pass

    app.dependency_overrides[get_db] = lambda: _DummyDB()
    app.dependency_overrides[get_current_user] = lambda: fake_user
    for dep in translation_ai_sync.router.dependencies:
        app.dependency_overrides[dep.dependency] = lambda: fake_user
    monkeypatch.setattr("translation_ai_sync_sso.get_user_roles_with_role_names", lambda db, uid: ["项目经理"])

    # 1. 启用 SSO 时签发一次性免登链接
    sso_client = AITranslationPlatformClient(base_url="http://43.132.156.72", sso_secret=TEST_SSO_SECRET)
    app.dependency_overrides[translation_ai_sync.get_client] = lambda: sso_client
    tc = TestClient(app)
    pid = str(uuid4())
    resp = tc.post("/translation-projects/ai-sync/sso-launch", json={"ai_project_id": pid})
    assert resp.status_code == 200
    data = resp.json()
    assert data["sso_enabled"] is True
    assert data["launch_url"].startswith("http://43.132.156.72/sso-callback#ticket=")
    assert f"&redirect=/projects/{pid}" in data["launch_url"]

    # 开放重定向拦截
    bad_resp = tc.post("/translation-projects/ai-sync/sso-launch", json={"target_path": "https://evil.com"})
    assert bad_resp.status_code == 422

    # 2. 未配置 SSO 密钥时优雅降级为普通直达 URL
    plain_client = AITranslationPlatformClient(
        base_url="http://43.132.156.72",
        username="svc",
        password="pwd",
        sso_secret="",
    )
    app.dependency_overrides[translation_ai_sync.get_client] = lambda: plain_client
    fallback = tc.post("/translation-projects/ai-sync/sso-launch", json={"ai_project_id": pid})
    assert fallback.status_code == 200
    assert fallback.json() == {
        "launch_url": f"http://43.132.156.72/projects/{pid}",
        "sso_enabled": False,
    }
    sso_client.close()
    plain_client.close()


def test_pretranslation_proxy_endpoints_and_validation(monkeypatch):
    app = FastAPI()
    app.include_router(translation_ai_sync.router)
    fake_user = SimpleNamespace(id=uuid4(), username="staff02", full_name="项目专员")
    project_id = uuid4()
    ai_project_id = uuid4()
    file_id = uuid4()
    run_id = uuid4()
    task_id = uuid4()

    class _DummyDB:
        pass

    app.dependency_overrides[get_db] = lambda: _DummyDB()
    app.dependency_overrides[get_current_user] = lambda: fake_user
    for dep in translation_ai_sync.router.dependencies:
        app.dependency_overrides[dep.dependency] = lambda: fake_user
    monkeypatch.setattr("translation_ai_sync_sso.get_user_roles_with_role_names", lambda db, uid: ["项目经理"])
    monkeypatch.setattr(translation_ai_sync, "_project", lambda db, pid, lock=False: SimpleNamespace(id=project_id))
    monkeypatch.setattr(
        translation_ai_sync,
        "_binding",
        lambda db, pid, required=False: SimpleNamespace(translation_project_id=project_id, ai_project_id=ai_project_id),
    )

    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/auth/sso/exchange":
            return httpx.Response(200, json={"access_token": "actor-tok"})
        if request.url.path == f"/api/projects/{ai_project_id}/pretranslation-runs":
            body = json.loads(request.content.decode("utf-8"))
            calls.append(("create", body))
            return httpx.Response(
                202,
                json={
                    "id": str(run_id),
                    "project_id": str(ai_project_id),
                    "status": "running",
                    "progress": 25,
                    "message": "正在执行 AI 翻译",
                    "total_files": 1,
                    "completed_files": 0,
                    "tasks": [{"id": str(task_id), "run_id": str(run_id), "file_record_id": str(file_id), "status": "running", "progress": 25}],
                },
            )
        if request.url.path == f"/api/pretranslation-runs/{run_id}":
            calls.append(("get_run", str(run_id)))
            return httpx.Response(200, json={"id": str(run_id), "status": "completed", "progress": 100, "tasks": []})
        if request.url.path == f"/api/projects/{ai_project_id}/pretranslation-tasks/active":
            calls.append(("active", str(ai_project_id)))
            return httpx.Response(200, json={"tasks": [{"id": str(task_id), "status": "running", "progress": 50}]})
        if request.url.path == f"/api/pretranslation-tasks/{task_id}/cancel":
            calls.append(("cancel", str(task_id)))
            return httpx.Response(200, json={"id": str(task_id), "status": "canceled", "progress": 100})
        return httpx.Response(404)

    sso_client = AITranslationPlatformClient(
        base_url="http://43.132.156.72",
        sso_secret=TEST_SSO_SECRET,
        transport=httpx.MockTransport(handler),
    )
    app.dependency_overrides[translation_ai_sync.get_client] = lambda: sso_client
    tc = TestClient(app)

    # 参数校验：未开启任何方式应返回 422
    bad = tc.post(
        f"/translation-projects/{project_id}/ai-sync/pretranslation-runs",
        json={"file_ids": [str(file_id)], "use_tm": False, "use_llm": False, "use_term_base": False, "use_glossary": False},
    )
    assert bad.status_code == 422

    # 正常发起预翻译
    created = tc.post(
        f"/translation-projects/{project_id}/ai-sync/pretranslation-runs",
        json={"file_ids": [str(file_id)], "use_tm": True, "tm_scope_mode": "language_pair_all", "use_llm": True, "llm_model": "google/gemini-4-hydrogen"},
    )
    assert created.status_code == 200
    assert created.json()["id"] == str(run_id)

    # 查询进度、活跃任务、取消任务
    run_res = tc.get(f"/translation-projects/{project_id}/ai-sync/pretranslation-runs/{run_id}")
    assert run_res.status_code == 200 and run_res.json()["status"] == "completed"
    act_res = tc.get(f"/translation-projects/{project_id}/ai-sync/pretranslation-tasks/active")
    assert act_res.status_code == 200 and len(act_res.json()["tasks"]) == 1
    can_res = tc.post(f"/translation-projects/{project_id}/ai-sync/pretranslation-tasks/{task_id}/cancel")
    assert can_res.status_code == 200 and can_res.json()["status"] == "canceled"
    assert [c[0] for c in calls] == ["create", "get_run", "active", "cancel"]
    sso_client.close()
