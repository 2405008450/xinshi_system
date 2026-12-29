"""客户合同按项目类型维护，项目合同按当前客户归属实时汇总。"""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from annotation_models import AnnotationProject
from development_models import DevelopmentProject
from customer_contracts import contract_model, available, clean_path, project_column
from database import get_db
from interpretation_models import InterpretationProject
from models import Client, SubClient, TranslationProject
from recruitment_models import RecruitmentProject
from routers.auth import require_any_permission, require_permission

Module = Literal['translation', 'interpretation', 'annotation', 'recruitment', 'development']
MODELS = dict(translation=TranslationProject, interpretation=InterpretationProject,
              annotation=AnnotationProject, recruitment=RecruitmentProject, development=DevelopmentProject)
router = APIRouter(prefix='/customer-contracts', tags=['客户合同'])


class ContractWrite(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: int = Field(ge=0)
    path: str | None = Field(max_length=4000)
    files: list[str]


def _check(db, client_id, lock=False):
    query = db.query(Client.id).filter(Client.id == client_id)
    if (query.with_for_update() if lock else query).first() is None:
        raise HTTPException(404, '客户不存在')
    if not available(db):
        raise HTTPException(503, '客户合同表尚未初始化')


def _data(row):
    return dict(path=row.path or '', files=row.files, revision=row.revision) if row else dict(path='', files=[], revision=0)


@router.get('/{client_id}/{module}', dependencies=[Depends(require_any_permission('clients:read', 'projects:write'))])
def get_contract(client_id: UUID, module: Module, db: Session = Depends(get_db)):
    _check(db, client_id)
    return _data(db.query(contract_model(module)).filter_by(client_id=client_id, module=module).one_or_none())


@router.put('/{client_id}/{module}')
def update_contract(client_id: UUID, module: Module, payload: ContractWrite, db: Session = Depends(get_db),
                    user=Depends(require_permission('clients:write'))):
    from contract_attachments import validate_contract_files
    _check(db, client_id, lock=True)
    row = db.query(contract_model(module)).filter_by(client_id=client_id, module=module).with_for_update().one_or_none()
    if (row.revision if row else 0) != payload.revision:
        raise HTTPException(409, '客户合同已被修改，请刷新后重新核对')
    path = clean_path(payload.path)
    files = validate_contract_files(db, payload.files, actor_id=user.id, existing=row.files if row else ())
    if row is None:
        row = contract_model(module)(module=module, client_id=client_id, revision=1)
        db.add(row)
    elif (row.path, row.files) != (path, files):
        row.revision += 1
    row.path, row.files = path, files
    db.flush()
    data = _data(row)
    db.commit()
    return data


@router.get('/{client_id}/{module}/projects', dependencies=[
    Depends(require_permission('clients:read')), Depends(require_permission('projects:read'))])
def project_contracts(client_id: UUID, module: Module, page: int = Query(1, ge=1),
                      page_size: int = Query(10, ge=1, le=50), db: Session = Depends(get_db)):
    _check(db, client_id)
    model = MODELS[module]
    col = project_column(module)
    contract = contract_model(module)
    path = contract.path if module in ('translation', 'development') else model.contract_path
    # 保持与项目的实时关联。口译、标注和招聘的历史合同路径在项目表中，不能只查新附表。
    query = db.query(model.id, model.order_no, model.project_name, SubClient.client_short_name.label('sub_client'),
                     path.label('path'), contract.files).select_from(model).outerjoin(
        SubClient, model.sub_client_id == SubClient.id).outerjoin(contract, col == model.id).filter(
        or_(model.client_id == client_id, (model.client_id.is_(None) & (SubClient.parent_client_id == client_id))),
        or_(func.trim(path) != '', col.is_not(None)))
    total = query.with_entities(func.count()).scalar()
    data = query.order_by(model.order_no.desc(), model.id).offset((page-1)*page_size).limit(page_size).all()
    return dict(total=total, items=[dict(id=row.id, order_no=row.order_no, project_name=row.project_name,
                sub_client=row.sub_client, path=row.path or '', files=row.files or []) for row in data])
