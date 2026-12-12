"""本系统到 AI 翻译平台的单点登录（SSO）Ticket 签发与身份映射工具。"""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from urllib.parse import quote, urlsplit
from uuid import UUID, uuid4

from jose import jwt

from crud import get_user_roles_with_role_names
from permission_registry import SUPER_ROLE_NAMES

XINSHI_SSO_ISSUER = "xinshi-system"
XINSHI_SSO_AUDIENCE = "ai-translation-sso"
DEFAULT_SSO_TTL_SECONDS = 60
MIN_SSO_TTL_SECONDS = 15
MAX_SSO_TTL_SECONDS = 300
_SCHEME_PATH_RE = re.compile(r"^/[a-zA-Z][a-zA-Z0-9+.-]*:")


@dataclass(frozen=True)
class SsoActor:
    user_id: str
    username: str
    full_name: str
    is_admin: bool


def get_sso_secret(explicit_secret: str | None = None) -> str:
    raw = explicit_secret if explicit_secret is not None else os.getenv("AI_TRANSLATION_PLATFORM_SSO_SECRET", "")
    return str(raw or "").strip()


def get_sso_ttl_seconds(explicit_ttl: int | None = None) -> int:
    raw = explicit_ttl if explicit_ttl is not None else os.getenv("AI_TRANSLATION_PLATFORM_SSO_TTL_SECONDS", str(DEFAULT_SSO_TTL_SECONDS))
    try:
        ttl = int(raw)
    except (ValueError, TypeError):
        return DEFAULT_SSO_TTL_SECONDS
    return max(MIN_SSO_TTL_SECONDS, min(ttl, MAX_SSO_TTL_SECONDS))


def is_valid_base_url(base_url: str | None) -> bool:
    if not base_url:
        return False
    try:
        parsed = urlsplit(str(base_url).strip())
        return bool(
            parsed.scheme in ("http", "https")
            and parsed.netloc
            and not parsed.username
            and not parsed.password
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


def is_sso_configured(base_url: str | None = None, sso_secret: str | None = None) -> bool:
    resolved_base = (base_url if base_url is not None else os.getenv("AI_TRANSLATION_PLATFORM_BASE_URL", "")).strip()
    return is_valid_base_url(resolved_base) and bool(get_sso_secret(sso_secret))


def build_sso_actor(db, user) -> SsoActor:
    role_names: set[str] = set()
    if db is not None and getattr(user, "id", None) is not None:
        try:
            role_names = set(get_user_roles_with_role_names(db, user.id))
        except Exception:
            role_names = set()
    is_admin = not SUPER_ROLE_NAMES.isdisjoint(role_names)
    username = str(getattr(user, "username", "") or "").strip()
    full_name = str(getattr(user, "full_name", "") or "").strip() or username
    return SsoActor(
        user_id=str(getattr(user, "id", "")),
        username=username,
        full_name=full_name,
        is_admin=is_admin,
    )


def issue_sso_ticket(
    actor: SsoActor,
    *,
    purpose: str = "browser_sso",
    secret: str | None = None,
    ttl_seconds: int | None = None,
) -> str:
    resolved_secret = get_sso_secret(secret)
    if not resolved_secret:
        raise ValueError("尚未配置 AI 翻译平台 SSO 共享密钥")
    if not actor.user_id or not actor.username:
        raise ValueError("当前用户信息不完整，无法签发单点登录凭据")

    now = int(time.time())
    ttl = get_sso_ttl_seconds(ttl_seconds)
    payload = {
        "iss": XINSHI_SSO_ISSUER,
        "aud": XINSHI_SSO_AUDIENCE,
        "jti": str(uuid4()),
        "iat": now,
        "exp": now + ttl,
        "sub": actor.user_id,
        "username": actor.username,
        "full_name": actor.full_name,
        "is_admin": bool(actor.is_admin),
        "purpose": purpose,
    }
    return jwt.encode(payload, resolved_secret, algorithm="HS256")


def normalize_redirect_path(target_path: str | None = None, ai_project_id: UUID | str | None = None) -> str:
    if ai_project_id is not None and str(ai_project_id).strip():
        return f"/projects/{str(ai_project_id).strip()}"
    cleaned = str(target_path or "").strip()
    if not cleaned:
        return "/projects"
    if not cleaned.startswith("/") or cleaned.startswith("//") or cleaned.startswith("/\\") or _SCHEME_PATH_RE.match(cleaned):
        raise ValueError("目标跳转路径必须是合法的站内相对路径")
    if any(ch in cleaned for ch in ("\r", "\n", "\x00")):
        raise ValueError("目标跳转路径包含非法字符")
    return cleaned


def build_sso_launch_url(base_url: str, ticket: str, redirect_path: str) -> str:
    normalized_base = str(base_url or "").strip().rstrip("/")
    safe_redirect = normalize_redirect_path(redirect_path)
    encoded_redirect = quote(safe_redirect, safe="/?=&")
    return f"{normalized_base}/sso-callback#ticket={quote(ticket, safe='')}&redirect={encoded_redirect}"
