"""笔译项目与 AI 平台对接，共享文件只读访问。"""
from __future__ import annotations
import ntpath
import re
from datetime import datetime
from pathlib import Path
from threading import Lock
from time import monotonic
from uuid import UUID
from typing import Literal
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from ai_translation_platform_client import AIPlatformError, get_ai_translation_platform_client
from bounded_file_io import shared_file_io
from business_time import BUSINESS_TIMEZONE, business_iso
from database import get_db
from models import AppUser, ProjectFile, TranslationProject
from path_security import validate_managed_path
from project_file_service import collect_source_file_names, _is_reparse_point
from routers.auth import get_current_user, require_module_access
from translation_ai_sync_languages import parse_language_pair, supported_languages, resolve_language
from translation_ai_sync_models import TranslationProjectAiSync
from translation_ai_sync_sso import (
    build_sso_actor,
    build_sso_launch_url,
    issue_sso_ticket,
    normalize_redirect_path,
)

router = APIRouter(prefix="/translation-projects", tags=["translation-ai-sync"], dependencies=[Depends(require_module_access("projects:read", "projects:write"))])
get_client = get_ai_translation_platform_client
MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_TOTAL_BYTES = 500 * 1024 * 1024
MAX_FILES = 50
_tasks = {}
_task_lock = Lock()


def _missing_table(error):
    code = getattr(error.orig, "pgcode", None) or getattr(error.orig, "sqlstate", None)
    return code == "42P01" or ("no such table" in str(error.orig).lower() and "translation_project_ai_sync" in str(error.orig).lower())


def _binding(db, project_id, *, required=False):
    try:
        with db.begin_nested():
            return db.query(TranslationProjectAiSync).filter_by(translation_project_id=project_id).first()
    except DBAPIError as error:
        if not _missing_table(error):
            raise
        if required:
            raise HTTPException(503, "AI 平台同步表尚未迁移，请联系管理员显式执行迁移后重试") from error
        return None


def binding_payload(binding, client):
    if binding is None:
        return None
    return {"id": str(binding.id), "translation_project_id": str(binding.translation_project_id),
            "ai_project_id": str(binding.ai_project_id), "ai_project_name": binding.ai_project_name,
            "source_language": binding.source_language, "target_language": binding.target_language,
            "sync_status": binding.sync_status, "last_sync_error": binding.last_sync_error,
            "last_synced_at": business_iso(binding.last_synced_at), "created_at": business_iso(binding.created_at),
            "updated_at": business_iso(binding.updated_at), "ai_project_url": client.project_url(binding.ai_project_id)}


def attach_ai_sync_summaries(db, projects):
    """单次批量读取，缺表时仅回滚保存点，不中止列表事务。"""
    if not projects:
        return projects
    bindings = {}
    try:
        with db.begin_nested():
            rows = db.query(TranslationProjectAiSync).filter(TranslationProjectAiSync.translation_project_id.in_([item.id for item in projects])).all()
            bindings = {row.translation_project_id: row for row in rows}
    except DBAPIError as error:
        if not _missing_table(error):
            raise
    client = get_client()
    for project in projects:
        row = bindings.get(project.id)
        project.ai_sync = {"synced": row is not None, "ai_project_id": str(row.ai_project_id) if row else None,
                           "ai_project_url": client.project_url(row.ai_project_id) if row else None,
                           "sync_status": row.sync_status if row else None,
                           "last_synced_at": business_iso(row.last_synced_at) if row else None}
    return projects


def _project(db, project_id, lock=False):
    query = db.query(TranslationProject).filter_by(id=project_id)
    if lock:
        query = query.with_for_update()
    project = query.first()
    if project is None:
        raise HTTPException(404, "笔译项目不存在")
    return project


def _defaults(project):
    languages = parse_language_pair(project.language_pair or "")
    name = " ".join(part for part in (project.order_no, project.project_name) if part and str(part).strip())
    return {**languages, "order_no": project.order_no, "default_name": name, "name": name,
            # 笔译截止时间现有字段按业务本地 UTC+8 保存。
            "deadline": business_iso(project.customer_deadline_time), "access_level": "team",
            "translation_guidelines": "\n\n".join(f"{label}：{value.strip()}" for label, value in [
                ("客户专业要求", project.customer_requirement_professional), ("客户特殊要求", project.customer_requirement_special)] if value and value.strip())}


PROOFREAD_WORKFLOW_TEMPLATES = {"proofread", "proofread_only"}


class WorkflowStepOption(BaseModel):
    step_key: str | None = Field(None, max_length=64)
    name: str = Field(..., min_length=1, max_length=80)
    step_type: str | None = Field(None, max_length=32)


class ProjectOptions(BaseModel):
    name: str | None = Field(None, max_length=255)
    source_language: str | None = None
    target_language: str | None = None
    deadline: datetime | None = None
    access_level: Literal["team", "private", "public"] = "team"
    workflow_template_id: str | None = None
    workflow_steps: list[WorkflowStepOption] | None = None
    translation_guidelines: str | None = None
    force_create: bool = False


class BindRemoteProject(BaseModel):
    ai_project_id: UUID


class UncUpload(BaseModel):
    file_names: list[str] = Field(default_factory=list, max_length=MAX_FILES)
    files: list[str | dict] = Field(default_factory=list, max_length=MAX_FILES)
    project_options: ProjectOptions = Field(default_factory=ProjectOptions)
    threshold: float = Field(0.6, ge=0, le=1)
    collection_ids: list[UUID] = Field(default_factory=list)
    term_base_id: UUID | None = None
    source_language: str | None = None
    target_language: str | None = None
    target_languages: list[str] = Field(default_factory=list)
    document_parse_mode: str = "full"


def _call(method, *args, **kwargs):
    try:
        return method(*args, **kwargs)
    except AIPlatformError as error:
        raise HTTPException(error.status_code if error.status_code in {400, 404, 409, 413, 422, 429, 503, 504} else 502, error.message) from error


def _ensure_configured(client):
    status = client.configuration_status()
    if not status.get("configured"):
        raise HTTPException(503, status.get("message") or "AI 翻译平台尚未配置")


def _order_no_score(order_no, candidate_name):
    raw = (order_no or "").strip().casefold()
    name = (candidate_name or "").strip().casefold()
    if not raw or not name:
        return 0
    if raw in name:
        return 100
    compact_raw = re.sub(r"[^a-z0-9]", "", raw)
    compact_name = re.sub(r"[^a-z0-9]", "", name)
    if len(compact_raw) >= 6 and compact_raw in compact_name:
        return 90
    core = re.sub(r"^[a-z]+", "", compact_raw)
    if len(core) >= 6 and core in compact_name:
        return 75
    return 0


def _candidate_summary(item, client, match_score=0):
    project_id = item.get("id")
    return {
        "id": str(project_id) if project_id else "",
        "name": item.get("name") or "",
        "status": item.get("status") or "",
        "progress": item.get("progress") or 0,
        "file_count": item.get("file_count") or 0,
        "creator": item.get("creator") or "",
        "source_language": item.get("source_language") or "",
        "target_language": item.get("target_language") or "",
        "created_at": item.get("created_at"),
        "match_score": match_score,
        "ai_project_url": client.project_url(project_id) if project_id else None,
    }


def _find_remote_candidates(client, keyword, *, strict_contains=True):
    search = (keyword or "").strip()
    if not search or not callable(getattr(client, "list_projects", None)):
        return []
    raw_items = _items(client.list_projects(search=search, page=1, page_size=50))
    if strict_contains and not raw_items:
        core_dash = re.sub(r"^[A-Za-z]+-?", "", search).strip()
        if core_dash and core_dash != search and len(re.sub(r"[^a-z0-9]", "", core_dash.casefold())) >= 6:
            raw_items = _items(client.list_projects(search=core_dash, page=1, page_size=50))
    matched, seen_ids = [], set()
    for item in raw_items:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        item_id = str(item.get("id"))
        if item_id in seen_ids:
            continue
        score = _order_no_score(search, item.get("name") or "")
        if strict_contains and score <= 0:
            continue
        seen_ids.add(item_id)
        matched.append(_candidate_summary(item, client, match_score=score))
    matched.sort(key=lambda item: (-item["match_score"], item["status"] == "draft", -(item["file_count"] or 0), -(item["progress"] or 0)))
    return matched


def _pick_auto_match(matches):
    strong = [item for item in matches if item["match_score"] >= 90]
    active_strong = [item for item in strong if item["status"] != "draft"]
    if len(active_strong) == 1:
        return active_strong[0]
    if not active_strong and len(strong) == 1:
        return strong[0]
    return None


def _bind_remote_detail(db, project, remote, user):
    detail = remote.get("project") if isinstance(remote, dict) and isinstance(remote.get("project"), dict) else remote
    if not isinstance(detail, dict) or not detail.get("id"):
        raise HTTPException(502, "AI 翻译平台未返回有效的项目信息")
    defaults = _defaults(project)
    source_language = resolve_language(detail.get("source_language") or "") or resolve_language(defaults.get("source_language") or "") or "zh-CN"
    target_language = resolve_language(detail.get("target_language") or "") or resolve_language(defaults.get("target_language") or "") or "en-US"
    binding = TranslationProjectAiSync(
        translation_project_id=project.id,
        ai_project_id=UUID(str(detail["id"])),
        ai_project_name=str(detail.get("name") or defaults.get("name") or project.project_name)[:255],
        source_language=source_language,
        target_language=target_language,
        last_synced_by=user.id,
        last_synced_at=datetime.now(BUSINESS_TIMEZONE),
        sync_status="synced",
    )
    db.add(binding)
    db.commit()
    return binding


def _sync(db, project, options, user, client, *, update_existing=True):
    _ensure_configured(client)
    binding = _binding(db, project.id, required=True)
    if binding is not None and not update_existing:
        return binding, None
    defaults = _defaults(project)
    payload = {key: defaults.get(key) for key in ("name", "source_language", "target_language", "deadline", "access_level", "translation_guidelines")}
    payload.update(options.model_dump(exclude_unset=True))
    if not payload.get("name") or not payload["name"].strip():
        raise HTTPException(422, "项目名称不能为空")
    payload["name"] = payload["name"].strip()
    if len(payload["name"]) > 255:
        raise HTTPException(422, "AI 平台项目名称不能超过 255 个字符")
    if isinstance(payload.get("deadline"), datetime):
        payload["deadline"] = business_iso(payload["deadline"])
    if binding is None:
        if not options.force_create and callable(getattr(client, "list_projects", None)) and (project.order_no or "").strip():
            matches = _call(_find_remote_candidates, client, project.order_no.strip(), strict_contains=True)
            if matches:
                auto_match = _pick_auto_match(matches)
                if auto_match is not None:
                    remote = _call(client.get_project, auto_match["id"])
                    binding = _bind_remote_detail(db, project, remote, user)
                    return binding, remote
                raise HTTPException(
                    409,
                    f"AI 翻译平台已存在包含单号 {project.order_no} 的项目（共 {len(matches)} 个），请直接关联已有项目或确认新建",
                )
        templates_cache = None
        if not payload.get("workflow_template_id"):
            templates_payload = _call(client.list_workflow_templates)
            templates_cache = templates_payload.get("items", []) if isinstance(templates_payload, dict) else (templates_payload if isinstance(templates_payload, list) else [])
            template_ids = [item.get("id") for item in templates_cache if isinstance(item, dict) and item.get("id")]
            for preferred in ("translate_review", "translate"):
                if preferred in template_ids:
                    payload["workflow_template_id"] = preferred
                    break
            else:
                if template_ids:
                    payload["workflow_template_id"] = template_ids[0]
        is_proofread_template = payload.get("workflow_template_id") in PROOFREAD_WORKFLOW_TEMPLATES
        if is_proofread_template:
            raw_source = (payload.get("source_language") or "").strip() if isinstance(payload.get("source_language"), str) else ""
            raw_target = (payload.get("target_language") or "").strip() if isinstance(payload.get("target_language"), str) else ""
            if raw_source or raw_target:
                if not raw_source or not raw_target:
                    raise HTTPException(422, "请同时选择源语种和目标语种，或全部留空")
                payload["source_language"] = resolve_language(raw_source)
                payload["target_language"] = resolve_language(raw_target)
                if not payload["source_language"] or not payload["target_language"]:
                    raise HTTPException(422, "请选择 AI 平台支持的源语种和目标语种")
                if payload["source_language"] == payload["target_language"]:
                    raise HTTPException(422, "源语种与目标语种不能相同")
            else:
                payload["source_language"] = None
                payload["target_language"] = None
        else:
            if not payload.get("source_language") or not payload.get("target_language"):
                raise HTTPException(422, "无法自动识别项目语言对，请先选择源语种和目标语种")
            for key in ("source_language", "target_language"):
                payload[key] = resolve_language(payload[key])
                if not payload[key]:
                    raise HTTPException(422, "请选择 AI 平台支持的源语种和目标语种")
            if payload["source_language"] == payload["target_language"]:
                raise HTTPException(422, "源语种与目标语种不能相同")
        raw_steps = payload.get("workflow_steps")
        if raw_steps is not None:
            if not isinstance(raw_steps, list) or not raw_steps:
                raise HTTPException(422, "项目流程至少需要包含一个阶段")
            normalized_steps = []
            for idx, step in enumerate(raw_steps):
                step_name = str(step.get("name") or "").strip()
                if not step_name:
                    raise HTTPException(422, f"第 {idx + 1} 个流程阶段名称不能为空")
                if is_proofread_template:
                    normalized_steps.append({
                        "step_key": step.get("step_key") or f"step_{idx + 1}",
                        "name": step_name,
                        "step_type": step.get("step_type") or "custom",
                    })
                elif idx == 0:
                    normalized_steps.append({
                        "step_key": "translate",
                        "name": "翻译",
                        "step_type": "translation",
                    })
                else:
                    normalized_steps.append({
                        "step_key": (step.get("step_key") or f"step_{idx + 1}").strip() or f"step_{idx + 1}",
                        "name": step_name,
                        "step_type": (step.get("step_type") or "custom").strip() or "custom",
                    })
            payload["workflow_steps"] = normalized_steps
        else:
            payload.pop("workflow_steps", None)
        remote = _call(client.create_project, {key: value for key, value in payload.items() if key not in {"translation_guidelines", "force_create"}})
        binding_source = payload.get("source_language") or resolve_language(defaults.get("source_language") or "") or "zh-CN"
        binding_target = payload.get("target_language") or resolve_language(defaults.get("target_language") or "") or "en-US"
        binding = TranslationProjectAiSync(translation_project_id=project.id, ai_project_id=UUID(str(remote["id"])),
            ai_project_name=payload["name"], source_language=binding_source, target_language=binding_target,
            last_synced_by=user.id, last_synced_at=datetime.now(BUSINESS_TIMEZONE), sync_status="synced")
        db.add(binding)
        # 远端创建成功立即保存映射，规范同步失败也不会重复建项。
        db.commit()
    try:
        update = {key: value for key, value in payload.items() if key in {"name", "deadline", "access_level", "translation_guidelines"}}
        remote = _call(client.update_project, binding.ai_project_id, update)
        binding.ai_project_name = payload["name"]
        binding.sync_status = "synced"
        binding.last_sync_error = None
        binding.last_synced_at = datetime.now(BUSINESS_TIMEZONE)
        binding.last_synced_by = user.id
        db.commit()
        return binding, remote
    except HTTPException as error:
        binding.sync_status = "error"
        binding.last_sync_error = str(error.detail)
        db.commit()
        raise


def _source_paths(db, project):
    # 以「项目文件」表中的最新原文路径为准；仅在无项目文件记录时回退母订单历史 network_file_path。
    file_paths = list(dict.fromkeys(
        row.storage_path.strip()
        for row in db.query(ProjectFile).filter_by(translation_project_id=project.id).all()
        if row.storage_path and row.storage_path.strip()
    ))
    if file_paths:
        return file_paths
    fallback = (project.network_file_path or "").strip()
    return [fallback] if fallback else []


def _assert_plain_unc_path(value):
    normalized = validate_managed_path(value)
    if not normalized or not normalized.startswith("\\\\"):
        raise ValueError("仅支持企业白名单内的 UNC 共享路径")
    drive, tail = ntpath.splitdrive(normalized)
    current = drive
    for segment in [part for part in tail.split("\\") if part]:
        current = ntpath.join(current, segment)
        if _is_reparse_point(Path(current)):
            raise ValueError("共享路径及其父目录不能使用符号链接或目录联接")
    return normalized


def _enumerate_files(paths):
    files, errors, seen = [], [], set()
    for raw in paths:
        try:
            normalized = validate_managed_path(raw)
            if not normalized or not normalized.startswith("\\\\"):
                raise ValueError("仅支持企业白名单内的 UNC 共享路径")
            normalized = _assert_plain_unc_path(normalized)
            path = Path(normalized)
            names = collect_source_file_names(path)
            is_file = path.is_file()
            for name in names:
                candidate = validate_managed_path(normalized if is_file else ntpath.join(normalized, name))
                if candidate.casefold() in seen:
                    continue
                seen.add(candidate.casefold())
                if _is_reparse_point(Path(candidate)):
                    continue
                size = Path(candidate).stat().st_size
                files.append({"name": name, "path": candidate, "size": size, "selectable": size <= MAX_FILE_BYTES,
                              "reason": "单个文件不能超过 100 MB" if size > MAX_FILE_BYTES else ""})
        except (ValueError, OSError) as error:
            errors.append(str(error))
    return {"files": files, "errors": errors}


def _read_unc_files(paths, selections):
    listing = _enumerate_files(paths)
    selected, total = [], 0
    for selection in selections:
        raw = (selection.get("path") or selection.get("name")) if isinstance(selection, dict) else selection
        if not isinstance(raw, str) or not raw:
            raise ValueError("请选择有效的共享文件")
        # 只允许当前项目服务端重新枚举的候选，禁止读取其他项目文件。
        if "\\" in raw or "/" in raw:
            normalized = validate_managed_path(raw)
            matches = [item for item in listing["files"] if item["path"].casefold() == (normalized or "").casefold()]
        else:
            if ntpath.basename(raw) != raw or raw in {".", ".."}:
                raise ValueError("文件名不能包含路径穿越")
            matches = [item for item in listing["files"] if item["name"] == raw]
        if len(matches) != 1 or not matches[0]["selectable"]:
            raise ValueError("所选文件不存在、重名或不属于当前项目的可用共享文件")
        item = matches[0]
        path = Path(_assert_plain_unc_path(item["path"]))
        if _is_reparse_point(path) or not path.is_file():
            raise ValueError("共享文件不能使用符号链接或目录联接")
        with path.open("rb") as stream:
            content = stream.read(MAX_FILE_BYTES + 1)
        total += len(content)
        if len(content) > MAX_FILE_BYTES or total > MAX_TOTAL_BYTES:
            raise ValueError("文件大小超过上传限制")
        selected.append((item["name"], content, "application/octet-stream"))
    return selected


def _items(value):
    if isinstance(value, list):
        return value
    return value.get("items", value.get("templates", value.get("collections", value.get("term_bases", [])))) if isinstance(value, dict) else []


def _upload_params(db, project, settings, params):
    defaults = _defaults(project)
    binding = _binding(db, project.id)
    source = params.get("source_language") or (binding.source_language if binding else settings.source_language or defaults.get("source_language"))
    targets = params.get("target_languages") or [params.get("target_language") or (binding.target_language if binding else settings.target_language or defaults.get("target_language"))]
    source = resolve_language(source or "")
    targets = list(dict.fromkeys(resolve_language(value or "") for value in targets))
    if not source or not targets or None in targets or source in targets:
        raise HTTPException(422, "请选择有效且不同的源语种和目标语种")
    if len(targets) > 1 and (params.get("collection_ids") or params.get("term_base_id")):
        raise HTTPException(422, "多目标语种上传不能绑定单一语言对的记忆库或术语库")
    if binding is None:
        settings.source_language = source
        settings.target_language = targets[0]
        settings.__pydantic_fields_set__.update({"source_language", "target_language"})
    params.update(source_language=source, target_language=targets[0], target_languages=targets)
    return params


def _record_task(task, project_id, binding):
    task_id = task.get("task_id")
    if task_id:
        with _task_lock:
            now = monotonic()
            for key, value in list(_tasks.items()):
                if value[2] < now:
                    _tasks.pop(key, None)
            if len(_tasks) >= 2000:
                _tasks.pop(next(iter(_tasks)))
            _tasks[str(task_id)] = (project_id, binding.ai_project_id, now + 86400)


def _scoped_client(client, db, user):
    if user is not None and hasattr(client, "with_actor"):
        return client.with_actor(build_sso_actor(db, user))
    return client


class SsoLaunchRequest(BaseModel):
    ai_project_id: UUID | None = None
    target_path: str | None = Field(None, max_length=500)


class PretranslationRunPayload(BaseModel):
    file_ids: list[UUID] = Field(..., min_length=1, max_length=200)
    use_tm: bool = True
    tm_collection_ids: list[UUID] = Field(default_factory=list)
    tm_scope_mode: Literal["selected", "language_pair_all"] = "language_pair_all"
    tm_threshold: float = Field(0.75, ge=0.5, le=1.0)
    tm_skip_confirmed: bool = True
    tm_overwrite_fuzzy: bool = True
    tm_auto_confirm_exact: bool = True
    use_glossary: bool = False
    glossary_base_ids: list[UUID] = Field(default_factory=list)
    use_term_base: bool = False
    term_base_ids: list[UUID] = Field(default_factory=list)
    use_llm: bool = True
    llm_scope: Literal["fuzzy_only", "none_only", "empty_target_only", "all", "all_with_exact"] = "all"
    llm_provider: Literal["auto", "deepseek", "openrouter"] = "openrouter"
    llm_model: str | None = Field(default="google/gemini-4-hydrogen", max_length=120)
    llm_translation_unit: Literal["paragraph", "sentence"] = "paragraph"
    llm_translation_scenario: Literal["standard", "mixed"] = "standard"
    temporary_prompt: str = Field(default="", max_length=8000)


DEFAULT_PRETRANSLATION_LLM_MODELS = [
    {"id": "google/gemini-4-hydrogen", "name": "Gemini 4 Hydrogen（默认）", "provider": "openrouter"},
    {"id": "google/gemini-4-neon", "name": "Gemini 4 Neon", "provider": "openrouter"},
    {"id": "google/gemini-4-argon", "name": "Gemini 4 Argon", "provider": "openrouter"},
    {"id": "google/gemini-3.8-flash", "name": "Gemini 3.8 Flash", "provider": "openrouter"},
    {"id": "openai/gpt-6.2-sol", "name": "GPT-6.2 Sol", "provider": "openrouter"},
    {"id": "openai/gpt-6.1-terra", "name": "GPT-6.1 Terra", "provider": "openrouter"},
    {"id": "openai/gpt-6.1-sol", "name": "GPT-6.1 Sol", "provider": "openrouter"},
    {"id": "openai/gpt-6-luna", "name": "GPT-6 Luna", "provider": "openrouter"},
    {"id": "openai/gpt-5.4-mini", "name": "GPT-5.4 Mini", "provider": "openrouter"},
    {"id": "deepseek/deepseek-v4.1-flash", "name": "DeepSeek V4.1 Flash", "provider": "openrouter"},
    {"id": "deepseek/deepseek-chat", "name": "DeepSeek Chat（直连）", "provider": "deepseek"},
]


@router.get("/ai-sync/options")
def options(db: Session = Depends(get_db), user: AppUser = Depends(get_current_user), client=Depends(get_client)):
    status = client.configuration_status()
    scoped = _scoped_client(client, db, user)
    result = {"configured": status.get("configured", False), "sso_enabled": bool(status.get("sso_enabled", False)),
              "configuration_message": status.get("message"),
              "available": False, "message": status.get("message"), "languages": supported_languages(),
              "workflow_templates": [], "collections": [], "term_bases": [], "glossary_bases": [],
              "llm_models": DEFAULT_PRETRANSLATION_LLM_MODELS, "upload_capabilities": {}}
    if not result["configured"]:
        return result
    try:
        glossary_bases = []
        if hasattr(scoped, "list_glossary_bases"):
            try:
                glossary_bases = _items(scoped.list_glossary_bases())
            except AIPlatformError:
                glossary_bases = []
        result.update(workflow_templates=_items(scoped.list_workflow_templates()), collections=_items(scoped.list_memory_collections()),
                      term_bases=_items(scoped.list_term_bases()), glossary_bases=glossary_bases,
                      upload_capabilities=scoped.upload_capabilities(), available=True, message=None)
    except AIPlatformError as error:
        result["message"] = error.message
    return result


@router.post("/ai-sync/sso-launch")
def sso_launch(payload: SsoLaunchRequest, db: Session = Depends(get_db),
               user: AppUser = Depends(get_current_user), client=Depends(get_client)):
    base_url = str(getattr(client, "base_url", "") or "").strip().rstrip("/")
    if not base_url:
        raise HTTPException(503, "AI 翻译平台地址尚未配置")
    try:
        redirect_path = normalize_redirect_path(payload.target_path, payload.ai_project_id)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error

    sso_ready = bool(getattr(client, "sso_enabled", lambda: False)())
    if not sso_ready:
        return {"launch_url": f"{base_url}{redirect_path}", "sso_enabled": False}

    actor = build_sso_actor(db, user)
    try:
        ticket = issue_sso_ticket(
            actor,
            purpose="browser_sso",
            secret=getattr(client, "sso_secret", None),
            ttl_seconds=getattr(client, "sso_ttl_seconds", None),
        )
    except ValueError as error:
        raise HTTPException(503, str(error)) from error
    return {"launch_url": build_sso_launch_url(base_url, ticket, redirect_path), "sso_enabled": True}


@router.get("/ai-sync/import-tasks/{task_id}")
def import_task(task_id: str, db: Session = Depends(get_db),
                user: AppUser = Depends(get_current_user), client=Depends(get_client)):
    _ensure_configured(client)
    with _task_lock:
        owner = _tasks.get(task_id)
    if not owner or owner[2] < monotonic():
        raise HTTPException(404, "导入任务不属于本系统或已过期；服务重启后请前往 AI 平台查看")
    binding = _binding(db, owner[0])
    if not binding or binding.ai_project_id != owner[1]:
        raise HTTPException(404, "导入任务关联已解除")
    return _call(_scoped_client(client, db, user).get_import_task, task_id)


@router.get("/{project_id}/ai-sync")
async def sync_status(project_id: UUID, auto_bind: bool = True, db: Session = Depends(get_db),
                      user: AppUser = Depends(get_current_user), client=Depends(get_client)):
    project = _project(db, project_id)
    binding = _binding(db, project_id)
    scoped = _scoped_client(client, db, user)
    try:
        listing = await shared_file_io.run(_enumerate_files, _source_paths(db, project))
    except HTTPException as error:
        listing = {"files": [], "errors": [str(error.detail)]}
    result = {"binding": binding_payload(binding, client), "defaults": _defaults(project), "unc_files": listing["files"],
              "unc_errors": listing["errors"], "remote_project": None, "remote_error": None,
              "remote_candidates": [], "remote_candidates_error": None}
    if binding:
        try:
            result["remote_project"] = await run_in_threadpool(scoped.get_project, binding.ai_project_id)
        except AIPlatformError as error:
            result["remote_error"] = error.message
    elif client.configuration_status().get("configured") and (project.order_no or "").strip():
        try:
            candidates = await run_in_threadpool(
                _find_remote_candidates, scoped, project.order_no.strip(), strict_contains=True
            )
            auto_match = _pick_auto_match(candidates) if auto_bind else None
            if auto_match is not None:
                remote = await run_in_threadpool(scoped.get_project, auto_match["id"])
                try:
                    with db.begin_nested():
                        binding = _bind_remote_detail(db, project, remote, user)
                except DBAPIError as error:
                    if not _missing_table(error):
                        raise
                    binding = None
                if binding is not None:
                    result["binding"] = binding_payload(binding, client)
                    result["remote_project"] = remote
                else:
                    result["remote_candidates"] = candidates
            else:
                result["remote_candidates"] = candidates
        except AIPlatformError as error:
            result["remote_candidates_error"] = error.message
    return result


@router.get("/{project_id}/ai-sync/remote-candidates")
async def list_remote_candidates(project_id: UUID, search: str | None = None,
                                 db: Session = Depends(get_db),
                                 user: AppUser = Depends(get_current_user), client=Depends(get_client)):
    project = _project(db, project_id)
    _ensure_configured(client)
    keyword = (search or "").strip() or (project.order_no or "").strip()
    if not keyword:
        return {"items": []}
    scoped = _scoped_client(client, db, user)
    items = await run_in_threadpool(_find_remote_candidates, scoped, keyword, strict_contains=False)
    return {"items": items}


@router.post("/{project_id}/ai-sync/bind")
def bind_remote_project(project_id: UUID, payload: BindRemoteProject, db: Session = Depends(get_db),
                        user: AppUser = Depends(get_current_user), client=Depends(get_client)):
    _ensure_configured(client)
    project = _project(db, project_id, lock=True)
    if _binding(db, project.id, required=True) is not None:
        raise HTTPException(409, "当前项目已关联 AI 翻译平台项目，如需更换请先解除关联")
    scoped = _scoped_client(client, db, user)
    remote = _call(scoped.get_project, payload.ai_project_id)
    binding = _bind_remote_detail(db, project, remote, user)
    return {"binding": binding_payload(binding, client), "remote_project": remote}


@router.post("/{project_id}/ai-sync/project")
def sync_project(project_id: UUID, payload: ProjectOptions, db: Session = Depends(get_db),
                 user: AppUser = Depends(get_current_user), client=Depends(get_client)):
    scoped = _scoped_client(client, db, user)
    binding, remote = _sync(db, _project(db, project_id, lock=True), payload, user, scoped)
    return {"binding": binding_payload(binding, client), "remote_project": remote}


@router.post("/{project_id}/ai-sync/upload")
async def upload_local(project_id: UUID, files: list[UploadFile] = File(...), project_options: str = Form("{}"),
                       threshold: float = Form(0.6, ge=0, le=1), collection_ids: list[UUID] = Form([]),
                       term_base_id: UUID | None = Form(None), source_language: str | None = Form(None),
                       target_language: str | None = Form(None), target_languages: list[str] = Form([]),
                       document_parse_mode: str = Form("full"), db: Session = Depends(get_db),
                       user: AppUser = Depends(get_current_user), client=Depends(get_client)):
    try:
        settings = ProjectOptions.model_validate_json(project_options)
    except ValueError as error:
        raise HTTPException(422, "项目参数格式不正确") from error
    if not files or len(files) > MAX_FILES:
        raise HTTPException(422, "每次请选择 1 至 50 个文件")
    uploaded, total = [], 0
    for file in files:
        content = await file.read(MAX_FILE_BYTES + 1)
        total += len(content)
        if len(content) > MAX_FILE_BYTES or total > MAX_TOTAL_BYTES:
            raise HTTPException(413, "单文件不能超过 100 MB，单次上传不能超过 500 MB")
        uploaded.append((ntpath.basename(file.filename or "source.txt"), content, file.content_type or "application/octet-stream"))
    project = _project(db, project_id, lock=True)
    params = _upload_params(db, project, settings, dict(threshold=threshold, collection_ids=collection_ids,
        term_base_id=term_base_id, source_language=source_language, target_language=target_language,
        target_languages=target_languages, document_parse_mode=document_parse_mode))
    scoped = _scoped_client(client, db, user)
    binding, _ = await run_in_threadpool(_sync, db, project, settings, user, scoped, update_existing=False)
    task = await run_in_threadpool(_call, scoped.upload_source_documents, binding.ai_project_id, uploaded, **params)
    _record_task(task, project_id, binding)
    return {**task, "binding": binding_payload(binding, client)}


@router.post("/{project_id}/ai-sync/upload-unc")
async def upload_unc(project_id: UUID, payload: UncUpload, db: Session = Depends(get_db),
                     user: AppUser = Depends(get_current_user), client=Depends(get_client)):
    project = _project(db, project_id, lock=True)
    selections = payload.files or payload.file_names
    if not selections or len(selections) > MAX_FILES:
        raise HTTPException(422, "每次请选择 1 至 50 个共享文件")
    try:
        uploaded = await shared_file_io.run(_read_unc_files, _source_paths(db, project), selections)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    params = _upload_params(db, project, payload.project_options,
        payload.model_dump(exclude={"files", "file_names", "project_options"}))
    scoped = _scoped_client(client, db, user)
    binding, _ = await run_in_threadpool(_sync, db, project, payload.project_options, user, scoped, update_existing=False)
    task = await run_in_threadpool(_call, scoped.upload_source_documents, binding.ai_project_id, uploaded, **params)
    _record_task(task, project_id, binding)
    return {**task, "binding": binding_payload(binding, client)}


@router.post("/{project_id}/ai-sync/pretranslation-runs")
async def create_pretranslation_run(
    project_id: UUID,
    payload: PretranslationRunPayload,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
    client=Depends(get_client),
):
    _project(db, project_id)
    _ensure_configured(client)
    binding = _binding(db, project_id, required=True)
    if binding is None:
        raise HTTPException(409, "当前项目尚未关联 AI 翻译平台，请先同步或关联项目")
    if not (payload.use_tm or payload.use_glossary or payload.use_term_base or payload.use_llm):
        raise HTTPException(422, "请至少启用一种预翻译方式（记忆库匹配、术语库、词汇表或 AI 翻译）")
    if payload.use_tm and payload.tm_scope_mode == "selected" and not payload.tm_collection_ids:
        raise HTTPException(422, "指定记忆库模式下请至少选择一个记忆库，或切换为“同语种全部记忆库”")
    if payload.use_term_base and not payload.term_base_ids:
        raise HTTPException(422, "已启用术语库绑定，请至少选择一个术语库")
    if payload.use_glossary and not payload.glossary_base_ids:
        raise HTTPException(422, "已启用词汇表，请至少选择一个词汇表")
    scoped = _scoped_client(client, db, user)
    return await run_in_threadpool(
        _call,
        scoped.create_pretranslation_run,
        binding.ai_project_id,
        payload.model_dump(mode="json"),
    )


@router.get("/{project_id}/ai-sync/pretranslation-runs/{run_id}")
async def get_pretranslation_run(
    project_id: UUID,
    run_id: UUID,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
    client=Depends(get_client),
):
    _project(db, project_id)
    _ensure_configured(client)
    binding = _binding(db, project_id, required=True)
    if binding is None:
        raise HTTPException(404, "当前项目尚未关联 AI 翻译平台")
    scoped = _scoped_client(client, db, user)
    return await run_in_threadpool(_call, scoped.get_pretranslation_run, run_id)


@router.get("/{project_id}/ai-sync/pretranslation-tasks/active")
async def get_active_pretranslation_tasks(
    project_id: UUID,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
    client=Depends(get_client),
):
    _project(db, project_id)
    _ensure_configured(client)
    binding = _binding(db, project_id)
    if binding is None:
        return {"tasks": []}
    scoped = _scoped_client(client, db, user)
    return await run_in_threadpool(_call, scoped.list_active_pretranslation_tasks, binding.ai_project_id)


@router.post("/{project_id}/ai-sync/pretranslation-tasks/{task_id}/cancel")
async def cancel_pretranslation_task(
    project_id: UUID,
    task_id: UUID,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
    client=Depends(get_client),
):
    _project(db, project_id)
    _ensure_configured(client)
    binding = _binding(db, project_id, required=True)
    if binding is None:
        raise HTTPException(404, "当前项目尚未关联 AI 翻译平台")
    scoped = _scoped_client(client, db, user)
    return await run_in_threadpool(_call, scoped.cancel_pretranslation_task, task_id)


@router.delete("/{project_id}/ai-sync/binding")
def unbind(project_id: UUID, db: Session = Depends(get_db)):
    _project(db, project_id, lock=True)
    binding = _binding(db, project_id, required=True)
    if binding:
        db.delete(binding)
        db.commit()
    return {"unbound": True}
