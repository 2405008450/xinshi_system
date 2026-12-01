from pathlib import Path
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from database import get_db
from routers.auth import get_current_user
from workflow_extension_models import TechnicalTaskAttachment
from chat_time import api_time
import technical_development as tech

router = APIRouter(prefix='/technical-development/tasks', tags=['技术任务文件'])
MAX_BYTES = 25 * 1024 * 1024


def directory():
    from talent_attachment_service import talent_upload_dir
    path = talent_upload_dir() / 'technical_tasks'
    path.mkdir(parents=True, exist_ok=True)
    return path


def authorize(db, user, task_id):
    tech.require_user(user, db)
    return tech.get_task(db, task_id)


@router.get('/{task_id}/files')
def listing(task_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    authorize(db, user, task_id)
    return [api_time({'id': row.id, 'file_name': row.file_name, 'size': row.size, 'uploaded_at': row.uploaded_at}) for row in db.query(TechnicalTaskAttachment).filter_by(task_id=task_id).order_by(TechnicalTaskAttachment.uploaded_at)]


@router.post('/{task_id}/files')
async def upload(task_id: UUID, file: UploadFile = File(...), db=Depends(get_db), user=Depends(get_current_user)):
    task = authorize(db, user, task_id)
    db.query(tech.DevelopmentTask).filter_by(id=task.id).with_for_update().one()
    if db.query(TechnicalTaskAttachment).filter_by(task_id=task_id).count() >= 20:
        raise HTTPException(422, '每项任务最多上传20个文件')
    name = (file.filename or '').replace('\\', '/').split('/')[-1].strip()
    if not name or len(name) > 255:
        raise HTTPException(422, '文件名为空或过长')
    storage = uuid4().hex
    path = directory() / storage
    size = 0
    try:
        with path.open('xb') as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(422, '每个文件最大25MB')
                output.write(chunk)
        if not size:
            raise HTTPException(422, '不能上传空文件')
        row = TechnicalTaskAttachment(task_id=task_id, file_name=name, storage_name=storage, size=size, uploaded_by=user.id)
        db.add(row); db.commit()
    except BaseException:
        db.rollback(); path.unlink(missing_ok=True); raise
    finally:
        await file.close()
    return listing(task_id, db, user)


@router.get('/{task_id}/files/{file_id}')
def download(task_id: UUID, file_id: UUID, db=Depends(get_db), user=Depends(get_current_user)):
    authorize(db, user, task_id)
    row = db.query(TechnicalTaskAttachment).filter_by(task_id=task_id, id=file_id).first()
    if not row:
        raise HTTPException(404, '附件不存在')
    path = directory() / Path(row.storage_name).name
    if not path.is_file():
        raise HTTPException(404, '附件文件不存在')
    return FileResponse(path, filename=row.file_name, media_type='application/octet-stream')
