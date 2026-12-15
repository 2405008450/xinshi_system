"""笔译项目中的本地文件工作量统计，不写项目或计费数据。"""
from pathlib import Path
from typing import Literal
import shutil
import tempfile
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from routers.auth import get_current_user, require_any_permission
import document_word_count_jobs as jobs
from document_word_count_worker import EXTENSIONS
from translation_file_name_rules import normalize_single_file_name

router=APIRouter(prefix='/document-word-count',tags=['document_word_count'],dependencies=[Depends(require_any_permission('projects:read','projects:write','consultations:write'))])

ImageMode = Literal['off', 'detect', 'ocr', 'include']


class SinglePathSelection(BaseModel):
    path: str = Field(min_length=1, max_length=2048)
    include_hidden: bool = False
    include_extra: bool = False
    certificate: bool = False
    refresh: bool = False
    image_mode: ImageMode = 'detect'
    extraction_mode: Literal['full', 'pages_only'] = 'full'


class PathSelection(SinglePathSelection):
    recursive: bool = True
    relative_paths: list[str] = Field(default_factory=list,max_length=50)


@router.post('/single-path', dependencies=[Depends(require_any_permission('project_files:write','consultations:write'))])
def submit_single_path(payload: SinglePathSelection, user=Depends(get_current_user)):
    try:
        file = jobs.single_source_file(payload.path)
        name = normalize_single_file_name(file.name)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc

    if file.suffix.lower() not in EXTENSIONS:
        return {'name': name, 'message': '该格式暂不支持自动统计'}
    try:
        if file.stat().st_size > jobs.MAX_BYTES:
            return {'name': name, 'message': '单文件超过 50 MB'}
        job_id = jobs.submit(
            user.id, [(file.name, file)], include_hidden=payload.include_hidden,
            include_extra=payload.include_extra, extraction_mode=payload.extraction_mode, image_mode=payload.image_mode, certificate=payload.certificate, refresh=payload.refresh,
        )
        return {'name': name, 'job_id': job_id}
    except (ValueError, OSError) as exc:
        return {'name': name, 'message': str(exc) if isinstance(exc, ValueError) else '无法读取文件正文'}


@router.post('/discover')
def discover(payload:PathSelection):
    try:return dict(files=jobs.discover(payload.path,payload.recursive))
    except (ValueError,OSError) as exc:raise HTTPException(400,str(exc)) from exc

@router.post('/paths')
def submit_paths(payload:PathSelection,user=Depends(get_current_user)):
    try:
        files=jobs.selected_paths(payload.path,payload.relative_paths)
        return dict(job_id=jobs.submit(user.id,files,payload.include_hidden,payload.include_extra,extraction_mode=payload.extraction_mode, image_mode=payload.image_mode, certificate=payload.certificate, refresh=payload.refresh))
    except (ValueError,OSError) as exc:raise HTTPException(400,str(exc)) from exc

@router.post('/upload')
async def upload(files:list[UploadFile]=File(...),include_hidden:bool=Form(False),include_extra:bool=Form(False),image_mode:ImageMode=Form('detect'),certificate:bool=Form(False),extraction_mode:Literal['full','pages_only']=Form('full'),user=Depends(get_current_user)):
    if not 1<=len(files)<=jobs.MAX_FILES:raise HTTPException(400,'每批请选择 1 至 50 份文件')
    directory=Path(tempfile.mkdtemp(prefix='xinshi-word-count-')); selected=[];total=0
    try:
        for index,file in enumerate(files):
            name=str(file.filename or '').replace('\\','/').split('/')[-1]
            suffix=Path(name).suffix.lower()
            if suffix not in EXTENSIONS:raise ValueError('不支持的文件类型：'+name)
            path=directory/(str(index)+suffix);size=0
            with path.open('wb') as stream:
                while chunk:=await file.read(1024*1024):
                    size+=len(chunk);total+=len(chunk)
                    if size>jobs.MAX_BYTES or total>jobs.MAX_TOTAL:raise ValueError('单文件限 50 MB，每批合计限 200 MB')
                    stream.write(chunk)
            selected.append((name,path))
        identity=jobs.submit(user.id,selected,include_hidden,include_extra,directory,extraction_mode=extraction_mode,image_mode=image_mode,certificate=certificate)
        return dict(job_id=identity)
    except ValueError as exc:
        shutil.rmtree(directory,ignore_errors=True)
        raise HTTPException(400,str(exc)) from exc
    except Exception:
        shutil.rmtree(directory,ignore_errors=True)
        raise
    finally:
        for file in files:await file.close()

@router.get('/jobs/{identity}')
def status(identity:str,user=Depends(get_current_user)):
    result=jobs.status(user.id,identity)
    if result is None:raise HTTPException(404,'任务不存在或已过期，请重新统计')
    return result


@router.post('/jobs/{identity}/cancel')
def cancel(identity:str,user=Depends(get_current_user)):
    result=jobs.cancel(user.id,identity)
    if result is None:raise HTTPException(404,'任务不存在或已过期')
    return result
