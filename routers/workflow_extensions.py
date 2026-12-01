from uuid import UUID
from fastapi import APIRouter, Depends, Query
from database import get_db
from routers.auth import get_current_user, require_any_permission
import resume_processing_service as service
from workflow_extension_models import ResumeProcessing

router = APIRouter(prefix='/resume-processing', tags=['简历处理'], dependencies=[Depends(require_any_permission('talents:read', 'talents:write', 'translators:read', 'translators:write', 'recruitment_talents:read', 'recruitment_talents:write'))])
write = Depends(require_any_permission('talents:write', 'translators:write', 'recruitment_talents:write'))


def protect(db, user, row):
    from talent_privacy import can_view_talent_contacts
    # 沿用人才总库隐私范围，修改其他字段不能提升联系方式权限。
    data = service.serialize(row)
    visible = can_view_talent_contacts(db, user)
    if not visible:
        data['contacts'] = {key: '******' for key in data['contacts']}
    data['contacts_visible'] = visible
    return data


@router.get('')
def listing(keyword: str = Query('', max_length=500), source: str = '', processed: bool | None = None, skip: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100), db=Depends(get_db), user=Depends(get_current_user)):
    # 受限账号不通过关键词检索联系方式。
    from talent_privacy import can_view_talent_contacts
    result = service.listing(db, keyword, processed, source, skip, limit)
    result['items'] = [protect(db, user, db.get(ResumeProcessing, item['id'])) for item in result['items']]
    return result


@router.post('', dependencies=[write])
def create(data: service.ResumeWrite, db=Depends(get_db), user=Depends(get_current_user)):
    result = service.save(db, user, data)
    return protect(db, user, db.get(ResumeProcessing, result['id']))


@router.put('/{row_id}', dependencies=[write])
def update(row_id: UUID, data: service.ResumeWrite, db=Depends(get_db), user=Depends(get_current_user)):
    from talent_privacy import can_view_talent_contacts
    from fastapi import HTTPException
    row = db.get(ResumeProcessing, row_id)
    if row and not can_view_talent_contacts(db, user):
        if data.contacts != {key: '******' for key in row.contacts}:
            raise HTTPException(403, '无权修改他人联系方式')
        data = data.model_copy(update={'contacts': row.contacts})
    result = service.save(db, user, data, row_id)
    return protect(db, user, db.get(ResumeProcessing, result['id']))


@router.get('/{row_id}/actions')
def actions(row_id: UUID, db=Depends(get_db)):
    service.require_ready(db)
    return service.actions(db, row_id)


@router.post('/{row_id}/actions', dependencies=[write])
def create_action(row_id: UUID, data: service.ActionWrite, db=Depends(get_db), user=Depends(get_current_user)):
    return service.save_action(db, user, row_id, data)


@router.put('/{row_id}/actions/{action_id}', dependencies=[write])
def update_action(row_id: UUID, action_id: UUID, data: service.ActionWrite, db=Depends(get_db), user=Depends(get_current_user)):
    return service.save_action(db, user, row_id, data, action_id)
