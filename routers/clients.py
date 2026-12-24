from search_matching import keyword_ilike, keyword_or
from form_errors import integrity_error_detail
import logging
from datetime import date
from typing import Annotated, List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy import or_
from sqlalchemy.orm import Session

from database import get_db
from crud import (
    get_client, get_clients, count_clients,
    create_client, update_client, delete_client,
    get_sub_client, create_sub_client, update_sub_client, delete_sub_client
)
from schemas import ClientCreate, ClientUpdate, ClientResponse, SubClientCreate, SubClientUpdate, SubClientResponse
from routers.auth import get_current_user, require_module_access, require_permission, user_has_permission
from models import Client, SubClient
from client_duplicate_check import check as check_duplicates, parse_contacts
from client_registration_source import ClientRegistrationSource
from field_filtering import ensure_filter_fields, ensure_filter_operators, parse_field_filters
from pagination_schemas import ClientOptionResponse, PageResponse, resolve_page_total

router = APIRouter(prefix="/clients", tags=["clients"], dependencies=[Depends(require_module_access("clients:read", "clients:write"))])
logger = logging.getLogger(__name__)
from client_name_history import router as name_history_router
router.include_router(name_history_router)
from client_conversions import router as conversions_router
router.include_router(conversions_router)
from client_primary_managers import router as primary_manager_router
router.include_router(primary_manager_router)
from client_followups import router as followups_router
router.include_router(followups_router)
from client_followup_actions import router as followup_actions_router
router.include_router(followup_actions_router)

CLIENT_FILTER_FIELDS = {
    "client_code", "client_name", "client_short_name", "english_name", "english_short_name",
    "contact_names", "client_manager", "manager_contact", "field_level1", "field_level2", "country",
    "province", "city", "district", "client_status", "cooperation_start_date", "remarks",
}


def _field_filters(raw: Optional[str]):
    value = parse_field_filters(raw)
    ensure_filter_fields(value, CLIENT_FILTER_FIELDS)
    ensure_filter_operators(value, {field: ({"between"} if field == "cooperation_start_date" else {"in"} if field == "client_status" else {"contains"}) for field in CLIENT_FILTER_FIELDS})
    return value


def _manager_clients(db, user_id):
    from types import SimpleNamespace
    clients = [SimpleNamespace(id=row.id) for row in db.query(Client.id)]
    _add_project_managers(db, clients, user_id)
    return clients


@router.get("/project-manager-options")
def project_manager_options(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    managers = {manager['key']: manager['name']
                for client in _manager_clients(db, current_user.id)
                for manager in client.project_managers}
    return [{'value': key, 'label': name}
            for key, name in sorted(managers.items(), key=lambda item: (item[1].casefold(), item[0]))]


@router.get("/options", response_model=List[ClientOptionResponse])
def read_client_options(
    keyword: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=50),
    db: Session = Depends(get_db),
):
    query = db.query(Client)
    if keyword and keyword.strip():
        pattern = f"%{keyword.strip()}%"
        query = query.filter(keyword_or(lambda _search_part: or_(
            keyword_ilike(Client.client_code, _search_part),
            keyword_ilike(Client.client_name, _search_part),
            keyword_ilike(Client.client_short_name, _search_part),
            keyword_ilike(Client.english_name, _search_part),
            keyword_ilike(Client.english_short_name, _search_part),
        ), pattern))
    rows = query.order_by(Client.updated_at.desc(), Client.id.desc()).limit(limit).all()
    return [
        {
            "id": row.id,
            "client_code": row.client_code or "",
            "client_name": row.client_name or "",
            "client_short_name": row.client_short_name or row.client_name or "",
        }
        for row in rows
    ]

@router.get("/duplicate-check")
def check_client_duplicates(
    client_name: str = Query("", max_length=255),
    client_short_name: str = Query("", max_length=100),
    exclude_id: Optional[UUID] = None,
    contact_names: Annotated[Optional[List[str]], Query()] = None,
    db: Session = Depends(get_db), current_user=Depends(get_current_user),
):
    return check_duplicates(db, current_user.id, client_name, client_short_name,
                            exclude_id=exclude_id, contact_names=parse_contacts(contact_names or []))


DuplicateConfirmation = Annotated[Optional[str], Header(alias="X-Client-Duplicate-Confirmation", max_length=128)]


@router.post("/", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
def create_client_endpoint(
    client: ClientCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
    idempotency_key: Annotated[Optional[str], Header(alias="X-Idempotency-Key", min_length=8, max_length=128)] = None,
    duplicate_confirmation: DuplicateConfirmation = None,
):
    try:
        return create_client(db=db, client=client, idempotency_key=idempotency_key, actor=current_user,
                             duplicate_confirmation=duplicate_confirmation)
    except IntegrityError as exc:
        db.rollback()
        if idempotency_key:
            existing = db.query(Client).filter(Client.idempotency_key == idempotency_key).first()
            if existing:
                return get_client(db, existing.id)
        logger.exception("创建客户时触发数据库约束")
        raise HTTPException(status_code=400, detail=integrity_error_detail(exc, "客户数据不符合保存要求，请检查后重试"))

@router.get("/", response_model=List[ClientResponse], deprecated=True)
def read_clients(
    skip: int = 0,
    limit: int = Query(100, ge=1, le=500),
    client_code: Optional[str] = Query(None),
    client_name: Optional[str] = Query(None),
    client_short_name: Optional[str] = Query(None),
    english_name: Optional[str] = Query(None),
    client_manager: Optional[str] = Query(None),
    manager_contact: Optional[str] = Query(None),
    field_level1: Optional[str] = Query(None),
    field_level2: Optional[str] = Query(None),
    country: Optional[str] = Query(None),
    province: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    client_status: Optional[str] = Query(None),
    cooperation_start_date_from: Optional[date] = Query(None),
    cooperation_start_date_to: Optional[date] = Query(None),
    frequent_first: bool = Query(False),
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    return get_clients(
        db,
        skip=skip,
        limit=limit,
        client_code=client_code,
        client_name=client_name,
        client_short_name=client_short_name,
        english_name=english_name,
        client_manager=client_manager,
        manager_contact=manager_contact,
        field_level1=field_level1,
        field_level2=field_level2,
        country=country,
        province=province,
        city=city,
        district=district,
        client_status=client_status,
        cooperation_start_date_from=cooperation_start_date_from,
        cooperation_start_date_to=cooperation_start_date_to,
        frequent_first=frequent_first,
        field_filters=_field_filters(field_filters),
    )

@router.get("/count", deprecated=True)
def read_client_count(
    client_code: Optional[str] = Query(None),
    client_name: Optional[str] = Query(None),
    client_short_name: Optional[str] = Query(None),
    english_name: Optional[str] = Query(None),
    client_manager: Optional[str] = Query(None),
    manager_contact: Optional[str] = Query(None),
    field_level1: Optional[str] = Query(None),
    field_level2: Optional[str] = Query(None),
    country: Optional[str] = Query(None),
    province: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    client_status: Optional[str] = Query(None),
    cooperation_start_date_from: Optional[date] = Query(None),
    cooperation_start_date_to: Optional[date] = Query(None),
    field_filters: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    return {
        "total": count_clients(
            db,
            client_code=client_code,
            client_name=client_name,
            client_short_name=client_short_name,
            english_name=english_name,
            client_manager=client_manager,
            manager_contact=manager_contact,
            field_level1=field_level1,
            field_level2=field_level2,
            country=country,
            province=province,
            city=city,
            district=district,
            client_status=client_status,
            cooperation_start_date_from=cooperation_start_date_from,
            cooperation_start_date_to=cooperation_start_date_to,
            field_filters=_field_filters(field_filters),
        )
    }


@router.get("/page", response_model=PageResponse[ClientResponse])
def read_client_page(
    skip: int = 0,
    limit: int = Query(100, ge=1, le=500),
    client_code: Optional[str] = None,
    client_name: Optional[str] = None,
    client_short_name: Optional[str] = None,
    english_name: Optional[str] = None,
    client_manager: Optional[str] = None,
    manager_contact: Optional[str] = None,
    field_level1: Optional[str] = None,
    field_level2: Optional[str] = None,
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    client_status: Optional[str] = None,
    cooperation_start_date_from: Optional[date] = None,
    cooperation_start_date_to: Optional[date] = None,
    frequent_first: bool = Query(False),
    field_filters: Optional[str] = Query(None),
    include_project_managers: bool = False,
    project_manager_keys: Optional[str] = Query(None, max_length=10000),
    has_sub_clients: bool = False,
    sub_client_query: Optional[str] = Query(None, max_length=200),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    filters = dict(
        client_code=client_code, client_name=client_name,
        client_short_name=client_short_name, english_name=english_name,
        client_manager=client_manager, manager_contact=manager_contact,
        field_level1=field_level1, field_level2=field_level2,
        country=country, province=province, city=city, district=district,
        client_status=client_status,
        cooperation_start_date_from=cooperation_start_date_from,
        cooperation_start_date_to=cooperation_start_date_to,
        field_filters=_field_filters(field_filters),
        has_sub_clients=has_sub_clients,
        sub_client_query=sub_client_query,
    )
    if project_manager_keys:
        keys = set(project_manager_keys.split(","))
        filters["manager_client_ids"] = [
            client.id for client in _manager_clients(db, current_user.id)
            if any(manager["key"] in keys for manager in client.project_managers)
        ]
    items = get_clients(
        db, skip=skip, limit=limit, frequent_first=frequent_first, **filters,
    )
    from client_cohort import attach
    attach(db,items,start=cooperation_start_date_from or date.min if cooperation_start_date_from or cooperation_start_date_to else None,end=cooperation_start_date_to or date.max)
    if include_project_managers and items:
        _add_project_managers(db, items, current_user.id)
    return {
        "items": items,
        "total": resolve_page_total(
            items, skip, lambda: count_clients(db, **filters),
        ),
    }

@router.get("/{client_id}/projects", dependencies=[Depends(require_permission('projects:read'))])
def read_client_projects(
    client_id: UUID, manager_key: Optional[str] = Query(None, min_length=1, max_length=260),
    db: Session = Depends(get_db),
):
    if not db.query(Client.id).filter(Client.id == client_id).first():
        raise HTTPException(status_code=404, detail='客户不存在')
    if manager_key:
        if not manager_key.startswith('name:'):
            try:
                UUID(manager_key)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail='客户经理标识无效') from exc
        from client_project_managers import client_manager_project_groups
        return client_manager_project_groups(db, client_id, manager_key)
    from client_cooperation_projects import client_project_groups
    return client_project_groups(db, client_id)


@router.get("/{client_id}/split-references")
def read_client_split_references(
    client_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user),
):
    if not db.query(Client.id).filter(Client.id == client_id).first():
        raise HTTPException(status_code=404, detail='客户不存在')
    from client_cooperation_projects import client_split_references
    return client_split_references(db, client_id, current_user.id)


def _add_project_managers(db, clients, user_id):
    from client_project_managers import attach_client_project_managers

    attach_client_project_managers(
        db, clients,
        read_consultations=user_has_permission(db, user_id, 'consultations:read'),
        read_projects=user_has_permission(db, user_id, 'projects:read'),
    )


@router.get("/{client_id}", response_model=ClientResponse)
def read_client(
    client_id: UUID, include_project_managers: bool = False,
    db: Session = Depends(get_db), current_user=Depends(get_current_user),
):
    db_client = get_client(db, client_id=client_id)
    if not db_client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="客户不存在")
    from client_cohort import attach
    attach(db,[db_client])
    if include_project_managers:
        _add_project_managers(db, [db_client], current_user.id)
    return db_client

@router.put("/{client_id}", response_model=ClientResponse)
def update_client_endpoint(client_id: UUID, client_update: ClientUpdate, db: Session = Depends(get_db),
                           current_user=Depends(get_current_user), duplicate_confirmation: DuplicateConfirmation = None):
    try:
        db_client = update_client(db, client_id=client_id, client_update=client_update, actor_id=current_user.id,
                                  duplicate_confirmation=duplicate_confirmation)
    except IntegrityError as exc:
        db.rollback()
        detail = integrity_error_detail(exc, '客户资料不符合保存要求，请检查后重试')
        code = status.HTTP_409_CONFLICT if isinstance(detail, dict) and any(
            error['path'] == 'client_code' for error in detail['fieldErrors']
        ) else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=detail) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if not db_client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="客户不存在")
    return db_client

@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_client_endpoint(client_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    try:
        success = delete_client(db, client_id=client_id, actor_id=current_user.id)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="无法删除该客户：仍被咨询或项目引用，请先处理关联记录")
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="客户不存在")
    return None

# --- Sub Client Endpoints ---

@router.post("/{client_id}/sub_clients", response_model=SubClientResponse, status_code=status.HTTP_201_CREATED)
def create_sub_client_endpoint(
    client_id: UUID,
    sub_client: SubClientCreate,
    db: Session = Depends(get_db),
    idempotency_key: Optional[str] = Header(
        default=None, alias="X-Idempotency-Key", min_length=8, max_length=128,
    ),
):
    if sub_client.parent_client_id != client_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请求路径中的客户标识与提交内容不一致")
    if idempotency_key:
        existing = db.query(SubClient).filter(
            SubClient.idempotency_key == idempotency_key
        ).first()
        if existing:
            return get_sub_client(db, existing.id)
    try:
        return create_sub_client(
            db=db, sub_client=sub_client, idempotency_key=idempotency_key,
        )
    except IntegrityError as exc:
        db.rollback()
        if idempotency_key:
            existing = db.query(SubClient).filter(
                SubClient.idempotency_key == idempotency_key
            ).first()
            if existing:
                return get_sub_client(db, existing.id)
        logger.exception("创建子客户时触发数据库约束")
        raise HTTPException(status_code=400, detail=integrity_error_detail(exc, "子客户数据不符合保存要求，请检查后重试"))

@router.put("/sub_clients/{sub_id}", response_model=SubClientResponse)
def update_sub_client_endpoint(sub_id: UUID, sub_client_update: SubClientUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    try:
        db_sub = update_sub_client(db, sub_id=sub_id, sub_update=sub_client_update, actor_id=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if not db_sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="子客户不存在")
    return db_sub

@router.delete("/sub_clients/{sub_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sub_client_endpoint(sub_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    success = delete_sub_client(db, sub_id=sub_id, actor_id=current_user.id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="子客户不存在")
    return None


@router.get('/{client_id}/cohort')
def client_cohort_read(client_id:UUID,db:Session=Depends(get_db),current_user=Depends(get_current_user)):
    from client_cohort import snapshots
    if not db.get(Client,client_id):raise HTTPException(404,'客户不存在')
    return snapshots(db,[client_id])[str(client_id)]

@router.put('/{client_id}/cohort')
def client_cohort_write(client_id:UUID,data:dict,db:Session=Depends(get_db),current_user=Depends(get_current_user)):
    from client_cohort import ClientCohortOverride,snapshots
    from sqlalchemy import inspect
    from annotation_progress_time import business_now
    if not user_has_permission(db,current_user.id,'clients:write'):raise HTTPException(403,'没有客户编辑权限')
    if not db.get(Client,client_id):raise HTTPException(404,'客户不存在')
    cohort=data.get('cohort');reason=str(data.get('reason') or '').strip()
    if cohort not in {None,'new','old'} or not reason or len(reason)>2000:raise HTTPException(422,'请选择新客户、老客户或自动判断，并填写调整原因（最多2000字）')
    if not inspect(db.connection()).has_table(ClientCohortOverride.__tablename__):raise HTTPException(503,'客户新老设置尚未初始化')
    row=db.query(ClientCohortOverride).filter_by(client_id=client_id).with_for_update().first()
    if not row:row=ClientCohortOverride(client_id=client_id,history=[]);db.add(row)
    if data.get('expected_updated_at')!=(row.updated_at.isoformat() if row.updated_at else None):
        # API时间统一为UTC+8；历史无时区值也按业务时区比较。
        from annotation_progress_time import business_datetime
        if data.get('expected_updated_at')!=(business_datetime(row.updated_at).isoformat() if row.updated_at else None):raise HTTPException(409,'新老客户设置已更新，请重新读取后调整')
    row.history=[*(row.history or []),dict(before=row.cohort,after=cohort,reason=reason,actor=str(current_user.id),at=business_now().isoformat())]
    row.cohort=cohort;row.reason=reason;row.updated_by=current_user.id;row.updated_at=business_now();db.commit()
    return snapshots(db,[client_id])[str(client_id)]
