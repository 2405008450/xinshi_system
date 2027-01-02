"""四类财务共用的收款凭证。提取完成自动归档，每个账户最多一份在编记录。"""
import json
from collections import defaultdict
from datetime import date, datetime
from typing import Literal
import os
import subprocess
import sys
from pathlib import Path
from io import BytesIO
from threading import Timer
from time import monotonic
import payment_screenshot_progress as progress
from incoming_batch_ledger import batch as ledger_batch
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, Index, Integer, JSON, String, Text, Uuid, func
from sqlalchemy.exc import IntegrityError

from chat_time import api_time, now
from database import get_db
from editor_screenshot_models import EditorScreenshot as Image, EditorScreenshotBlob as Blob
import editor_screenshot_service as screenshots
from hr_access import can_manage_hr
from models import Base
from permission_service import get_user_permission_codes
from routers.auth import require_any_permission

ACCOUNTS = {
    '公司账户': {
        'gz_gf': '（广州总公司）广发网银', 'sz_pa_web': '（深圳分公司）平安电脑网页版',
        'sz_pa_mobile': '（深圳分公司）平安手机版', 'sh_gf': '（上海分公司）广发网银',
    },
    '个人银行': {f'{person}_{bank}': f'{name}{label}（手机版）'
             for person, name, banks in [('zzf','赵震锋', [('icbc','工行'),('boc','中行'),('cmb','招行'),('abc','农行')]),
                                          ('ljq','卢剑琴', [('boc','中行'),('cmb','招行')])]
             for bank, label in banks},
    '其他账户': {'alipay':'公司（赵震锋）支付宝', 'lulu':'LULU微信', 'shop':'店铺公司微信'},
}
write = require_any_permission('projects:write','finance:write')
read = require_any_permission('projects:read','finance:read','projects:write','finance:write')


def require_incoming_department(db=Depends(get_db), user=Depends(read)):
    if not can_manage_hr(db,user):
        raise HTTPException(403,'仅行政与财务部可访问进账核对')


router = APIRouter(prefix='/finance-payment-screenshots', tags=['付款截图'],
                   dependencies=[Depends(require_incoming_department)])


class Receipt(Base):
    __tablename__ = 'finance_payment_screenshot'
    id = Column(Uuid, primary_key=True, default=uuid4)
    account = Column(String(32), nullable=False)
    draft_key = Column(String(32), unique=True)
    content = Column(Text, nullable=False)
    results = Column(JSON, nullable=False, default=dict)
    revision = Column(Integer, nullable=False, default=1)
    created_by = Column(Uuid, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
    confirmed_by = Column(Uuid)
    confirmed_name = Column(String(255))
    confirmed_at = Column(DateTime(timezone=True))
    __table_args__ = (Index('ix_payment_screenshot_history', 'account', 'confirmed_at'),)


class Edit(BaseModel):
    id: UUID | None = None
    revision: int = 0
    content: str = Field(max_length=20000)
    upload_name: str | None = Field(default=None, min_length=1, max_length=512)


def check_account(key):
    if not any(key in group for group in ACCOUNTS.values()):
        raise HTTPException(404, '收款账户不存在')


def log_event(row,user,image,action,**details):
    results=row.results or {}
    event=dict(image=str(image),action=action,at=now().isoformat(),actor_id=str(user.id),
               actor=user.full_name or user.username,**details)
    row.results={**results,'_events':[*results.get('_events',[]),event]}


def archive_ready(row):
    ids=screenshots.references(row.content)
    if row.draft_key and (ids or row.results.get('_events')) and all(
            isinstance(row.results.get(str(i)),dict) and row.results[str(i)].get('rows') for i in ids):
        row.draft_key=None
        row.results={**row.results,'_archived_at':now().isoformat()}


def keep_original(row,image):
    original=row.results.get(str(image))
    if original is not None and not any(e.get('image')==str(image) and e.get('table') is not None
                                        for e in row.results.get('_events',[])):
        event=dict(image=str(image),action='原存档',table=original,actor=row.confirmed_name or '历史记录',
                   at=row.results.get('_archived_at') or api_time(row.confirmed_at or row.created_at).isoformat())
        row.results={**row.results,'_events':[*row.results.get('_events',[]),event]}


def remove_images(row,user,removed):
    for image in removed:
        key=str(image)
        clear_pending_ocr(row,key)
        if key in row.results.get('_upload_names', {}):
            names = dict(row.results['_upload_names'])
            del names[key]
            row.results = {**row.results, '_upload_names': names}
        entries=row.results.get('_incoming',[])
        linked=[r for r in entries if r['image']==key and (r.get('target') or r.get('history'))]
        keep_original(row,image)
        log_event(row,user,image,'删除',linked=len(linked))
        row.results={**row.results,'_incoming':[r for r in entries if r['image']!=key or r in linked]}
        if not linked:
            row.results.pop(key,None)


def clear_pending_ocr(row,image):
    pending=dict(row.results.get('_pending_ocr') or {})
    if pending.pop(str(image),None) is not None:
        results=dict(row.results)
        if pending:
            results['_pending_ocr']=pending
        else:
            results.pop('_pending_ocr',None)
        row.results=results


def public_results(results):
    return {k:v for k,v in (results or {}).items() if k not in ('_incoming_threads','_comparison_details','_pending_ocr')}


def serialize(row):
    return dict(id=str(row.id), revision=row.revision, content=row.content, results=public_results(row.results),
                confirmed_name=row.confirmed_name, confirmed_at=api_time(row.confirmed_at))


@router.get('')
def index(db=Depends(get_db), user=Depends(read)):
    from incoming_assignments import supervisor
    permissions = set(get_user_permission_codes(db,user.id))
    editable = bool(permissions & {'*','projects:write','finance:write'})
    drafts = {r.account:serialize(r) for r in db.query(Receipt).filter(Receipt.draft_key.isnot(None))}
    return dict(groups=ACCOUNTS, drafts=drafts, can_write=editable, can_confirm=editable,
                can_supervise=supervisor(user) or can_manage_hr(db,user),
                can_review_line=editable and (user.username or '').casefold() in {'williamzhao','lulu','ethan'})


@router.get('/{key}')
def history(key:str, skip:int=Query(0,ge=0), db=Depends(get_db), user=Depends(read)):
    check_account(key)
    records = db.query(Receipt).filter_by(account=key, draft_key=None).order_by(
        func.coalesce(Receipt.confirmed_at,Receipt.created_at).desc(), Receipt.id.desc()).offset(skip).limit(10)
    return [serialize(r) for r in records]


@router.get('/{key}/files')
def file_history(key:str, skip:int=Query(0,ge=0), limit:int=Query(10,ge=1,le=50),
                 db=Depends(get_db), user=Depends(read)):
    from payment_receipt_groups import grouped_files, describe_group, latest_file
    check_account(key)
    groups = grouped_files(db,key)
    return dict(items=[describe_group(group) for group in groups[skip:skip+limit]], total=len(groups),
                latest=latest_file(groups))


def draft(db,key,uid,revision):
    from incoming_payments import lock
    check_account(key)
    lock(db)
    row = db.query(Receipt).filter_by(id=uid, account=key, draft_key=key).populate_existing().with_for_update().first()
    if not row or row.revision != revision:
        raise HTTPException(409,'该账户记录已更新或存档，请重新打开核对')
    return row


def upload_names(db, key):
    groups = db.query(Receipt.results['_upload_names']).filter(Receipt.account == key)
    return {name for names, in groups if names for name in names.values()}


@router.get('/{key}/upload-info')
def upload_info(key: str, db=Depends(get_db), user=Depends(write)):
    check_account(key)
    # 每张有效截图只统计一次。旧记录没有核对耗时，用已存的 OCR 耗时。
    samples = []
    recent = db.query(Receipt.results).filter(Receipt.account == key).order_by(
        Receipt.created_at.desc(), Receipt.id.desc()).yield_per(10)
    for results, in recent:
        deleted = {e['image'] for e in results.get('_events', []) if e.get('action') == '删除'}
        for image, table in reversed(list(results.items())):
            if image.startswith('_') or image in deleted or not isinstance(table, dict):
                continue
            seconds = table.get('processing_seconds') or table.get('elapsed_seconds')
            if isinstance(seconds, (float, int)) and seconds > 0:
                samples.append(seconds)
                if len(samples) == 10:
                    break
        if len(samples) == 10:
            break
    return dict(names=sorted(upload_names(db, key)), samples=samples,
                initial_seconds=round(sum(progress.estimate(1_000_000).values()), 1))


@router.put('/{key}')
def save(key:str, data:Edit, db=Depends(get_db), user=Depends(write)):
    check_account(key)
    try:
        screenshots.validate_ordered_screenshots(data.content)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    ids = screenshots.valid_references(data.content)
    if len(ids)>9:
        raise HTTPException(422,'每条记录最多 9 张截图')
    if data.upload_name and not data.id:
        from incoming_payments import lock
        lock(db)
    row = draft(db,key,data.id,data.revision) if data.id else Receipt(
        account=key,draft_key=key,created_by=user.id,revision=0)
    added = ids - screenshots.references(row.content or '')
    if added and db.query(Image).join(Blob,Image.blob_sha256==Blob.sha256).filter(
            Image.id.in_(added), Image.uploaded_by==user.id, Image.retention_kind=='business',
            Blob.content_type.like('image/%')).count()!=len(added):
        raise HTTPException(422,'请上传本人导入的有效截图')
    row.results=row.results or {}
    if data.upload_name:
        if len(added) != 1:
            raise HTTPException(422, '每次保存须对应一张新截图')
        if data.upload_name in upload_names(db, key):
            raise HTTPException(409, f'本账户已有同名截图「{data.upload_name}」，未重复接收')
        added_id = next(iter(added))
        # 已保存但未完成识别的单张截图独立留档，可从历史记录中再次提取。
        # 只拆分本队列产生的单图草稿，不改变旧版多图草稿或手工备注。
        previous = screenshots.references(row.content or '')
        old_id = str(next(iter(previous))) if len(previous) == 1 else None
        if (old_id and previous.issubset(ids) and old_id in row.results.get('_upload_names', {})
                and not row.results.get(old_id) and any(
                    e.get('action') in ('提取失败','暂停识别','停止识别') and e.get('image') == old_id
                    for e in row.results.get('_events', []))):
            # 保留已验签的上传原文，兼容上传后切换了截图签名密钥的情形。
            added_token = next((m.group() for m in screenshots.INLINE_SCREENSHOT_RE.finditer(data.content)
                                if UUID(m.group(2)) == added_id), None)
            if added_token and data.content.replace(added_token, '', 1) == row.content:
                row.results = {**row.results, '_archived_at': now().isoformat()}
                row.draft_key = None
                row.revision += 1
                pending=row.results.get('_pending_ocr',{})
                if old_id in pending:
                    # 单图草稿转为历史记录后，入口变为“再次提取”。
                    row.results={**row.results,'_pending_ocr':{**pending,old_id:{
                        **pending[old_id],'revision':row.revision,'force':True}}}
                db.flush()
                row = Receipt(account=key, draft_key=key, created_by=user.id, revision=0, results={})
                data = data.model_copy(update={'content': added_token})
                ids = added
        names = {**row.results.get('_upload_names', {}), str(added_id): data.upload_name}
        row.results = {**row.results, '_upload_names': names}
    remove_images(row,user,screenshots.references(row.content or '')-ids)
    row.content = data.content
    archive_ready(row)
    row.revision += 1
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409,'已有在编记录，请重新打开核对') from exc
    return serialize(row)


@router.post('/{key}/{uid}/ocr/{image_id}/interrupt')
def interrupt_upload(key:str,uid:UUID,image_id:UUID,revision:int,action:Literal['pause','stop'],
                     db=Depends(get_db),user=Depends(write)):
    """只允许中止当前草稿。即使 OCR 在其他进程，也不能提交旧版本。"""
    check_account(key)
    row=db.query(Receipt).filter_by(id=uid,account=key).with_for_update().populate_existing().first()
    if (not row or row.revision!=revision or not row.draft_key
            or image_id not in screenshots.references(row.content) or row.results.get(str(image_id))):
        raise HTTPException(409,'截图已处理或已变化，请核实最新记录')
    row.revision+=1
    log_event(row,user,image_id,'暂停识别' if action=='pause' else '停止识别',
              filename=row.results.get('_upload_names',{}).get(str(image_id)))
    db.commit()
    progress.interrupt((user.id,key,uid,image_id),revision)
    return dict(revision=revision+1)


@router.delete('/{key}/{uid}/image/{image_id}')
def delete_image(key:str,uid:UUID,image_id:UUID,revision:int,db=Depends(get_db),user=Depends(write)):
    from incoming_payments import lock
    check_account(key)
    lock(db)
    row=db.query(Receipt).filter_by(id=uid,account=key).with_for_update().first()
    if not row or row.revision!=revision or image_id not in screenshots.references(row.content):
        raise HTTPException(409,'截图已删除或记录已更新，请刷新')
    remove_images(row,user,{image_id})
    row.content=screenshots.INLINE_SCREENSHOT_RE.sub(
        lambda m:'' if image_id in screenshots.references(m.group()) else m.group(),row.content)
    row.revision+=1
    archive_ready(row)
    db.commit()
    progress.interrupt((user.id,key,uid,image_id),revision)
    return serialize(row)


# 隔离 Paddle 原生运行库，限制并发和运行时间，截图只通过管道传入。
def recognize(content, on_phase=None, *, mobile=False):
    try:
        with subprocess.Popen([sys.executable, '-X', 'utf8', '-m', 'payment_screenshot_table', *(['--pingan-mobile'] if mobile else [])],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                cwd=Path(__file__).resolve().parent, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                env={**os.environ,'WORD_COUNT_OCR_ENGINE':'paddleocr','PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK':'True'}) as worker:
            progress.bind_worker(worker)
            timeout = Timer(120,worker.kill)
            timeout.start()
            table = None
            try:
                worker.stdin.write(content)
                worker.stdin.close()
                for line in worker.stdout:
                    if line.startswith(b'RECEIPT_PHASE=') and on_phase:
                        phase = line.split(b'=',1)[1].strip().decode('ascii')
                        if phase in ('recognizing','restoring'):
                            on_phase(phase)
                    elif line.startswith(b'RECEIPT_RESULT='):
                        table = json.loads(line.split(b'=',1)[1])
                if worker.wait():
                    raise HTTPException(503,'PaddleOCR 读取失败，请重试')
            finally:
                timeout.cancel()
        if not table or not table.get('rows'):
            raise HTTPException(422,'未识别到文字，请检查截图清晰度')
        return table
    except (OSError,subprocess.SubprocessError,ValueError) as exc:
        raise HTTPException(503,'PaddleOCR 读取失败，请重试') from exc


@router.get('/{key}/{uid}/ocr/{image_id}')
def ocr_status(key:str,uid:UUID,image_id:UUID,user=Depends(read)):
    return progress.status((user.id,key,uid,image_id))


def can_auto_match(key,table):
    from icbc_matching import PERSONAL
    if key=='sz_pa_web' or isinstance(table,dict) and table.get('layout')=='pingan_web':
        return key=='sz_pa_web' and isinstance(table,dict) and table.get('layout')=='pingan_web'
    return key in PERSONAL or key in ('gz_gf','sh_gf') or key=='sz_pa_mobile' and table.get('layout')=='pingan_mobile'


def matching_result(row,image_id,automatic,audit):
    from incoming_payments import manual_exclusion, possible_deposit_refund
    lines=[r for r in row.results.get('_incoming',[]) if r['image']==str(image_id)]
    return dict(automatic=automatic, at=now().isoformat(),
                manual_excluded=sum(bool(manual_exclusion(r)) for r in lines),
                overwritten=len({e['line'] for e in audit['overwrites'] if e['line'] is not None}),
                missing=sum(e['line'] is None for e in audit['overwrites']),
                pending=sum(not r.get('excluded') and not r.get('target') for r in lines),
                unparsed=sum(not r.get('excluded') and not r.get('fingerprint') and not r.get('target') for r in lines),
                uncertain=sum(bool(r.get('registered_link') and r.get('reason')) for r in lines),
                deposit_refunds=sum(possible_deposit_refund(r) for r in lines),
                booked=sum(bool(r.get('target') and not r.get('registered_link')) for r in lines))


@router.get('/{key}/{uid}/ocr/{image_id}/result/{operation_id}')
def saved_operation(key:str, uid:UUID, image_id:UUID, operation_id:UUID,
                    db=Depends(get_db), user=Depends(read)):
    """仅回读本人的已提交操作，不重新执行提取、匹配或通知。"""
    check_account(key)
    record=db.query(Receipt.content,Receipt.results['_events'],Receipt.revision).filter_by(
        id=uid,account=key).first()
    if not record or image_id not in screenshots.references(record[0]):
        raise HTTPException(404,'记录中没有该截图')
    event=next((e for e in reversed(record[1] or []) if e.get('image')==str(image_id)
                and e.get('operation_id')==str(operation_id) and e.get('actor_id')==str(user.id)),None)
    if event is None:
        return {'state':'pending'}
    if event['action']=='提取失败':
        return {'state':'failed','error':event.get('error')}
    row=db.query(Receipt).filter_by(id=uid,account=key,revision=record[2]).first()
    if not row or image_id not in screenshots.references(row.content):
        raise HTTPException(409,'记录已更新，请查看历史记录')
    return dict(state='saved',revision=row.revision,results=public_results(row.results))


@router.post('/{key}/{uid}/ocr/{image_id}')
def ocr(key:str, uid:UUID, image_id:UUID, revision:int, db=Depends(get_db), user=Depends(read),force:bool=False,
        operation_id:UUID|None=None,batch_id:UUID|None=None):
    from PIL import Image as PILImage
    job_key = (user.id,key,uid,image_id)
    check_account(key)
    writable = bool(set(get_user_permission_codes(db,user.id)) & {'*','projects:write','finance:write'})
    if force and not writable:
        raise HTTPException(403,'无重新提取权限')

    def lookup(lock=False):
        query = db.query(Receipt).filter_by(id=uid, account=key).populate_existing()
        row = (query.with_for_update() if lock else query).first()
        if not row or image_id not in screenshots.references(row.content):
            raise HTTPException(404,'记录中没有该截图')
        if row.revision != revision:
            raise HTTPException(409,'记录已更新，请重新打开核对')
        return row

    def failure(message):
        if writable:
            current=lookup(lock=True)
            log_event(current,user,image_id,'提取失败',error=message,operation_id=str(operation_id) if operation_id else None,
                      filename=current.results.get('_upload_names', {}).get(str(image_id)))
            db.commit()

    row = lookup()
    if not force and isinstance(row.results.get(str(image_id)),dict):
        return public_results(row.results)
    # 单独保存识别原表，不作为已核对结果，也不覆盖原来的有效流水。
    checkpoint=(row.results.get('_pending_ocr') or {}).get(str(image_id)) if writable else None
    if checkpoint and checkpoint['revision']==revision and checkpoint['force']==force:
        table=checkpoint['table']
        started=monotonic()
        db.rollback()
    else:
        content = db.query(Blob.content).join(Image,Image.blob_sha256==Blob.sha256).filter(Image.id==image_id).scalar()
        if not content:
            failure('找不到截图')
            raise HTTPException(404,'找不到截图')
        db.rollback()
        try:
            with PILImage.open(BytesIO(content)) as source:
                pixels = round(source.width*source.height*min(1,2400/max(source.size))**2)
        except (ValueError,OSError,PILImage.DecompressionBombError) as exc:
            failure('截图格式无效，请重新上传')
            raise HTTPException(422,'截图格式无效，请重新上传') from exc
        try:
            with progress.queued(job_key,pixels,revision) as job:
                table = recognize(content,job.advance,mobile=True) if key=='sz_pa_mobile' else recognize(content,job.advance)
                table['elapsed_seconds'] = max(.1,round(monotonic()-job.started,1))
        except HTTPException as exc:
            failure(str(exc.detail))
            raise
        if not writable:
            return public_results({**row.results,str(image_id):table})
        started=job.started
        row=lookup(lock=True)
        if not force and isinstance(row.results.get(str(image_id)),dict):
            return public_results(row.results)
        checkpoint=dict(revision=revision,force=force,table=table,token=str(uuid4()))
        pending={**row.results.get('_pending_ocr',{}),str(image_id):checkpoint}
        row.results={**row.results,'_pending_ocr':pending}
        db.commit()

    try:
        with progress.processing(job_key), ledger_batch(db,user,('upload',key),batch_id if not force else None):
            from incoming_payments import lock
            lock(db)
            row=lookup(lock=True)
            current=(row.results.get('_pending_ocr') or {}).get(str(image_id))
            if not current or current['token']!=checkpoint['token']:
                raise HTTPException(409,'截图已更新，请重新打开核对')
            clear_pending_ocr(row,image_id)
            from incoming_payments import process
            old=row.results.get(str(image_id))
            keep_original(row,image_id)
            row.results={**row.results,str(image_id):table}
            automatic = can_auto_match(key,table) and (bool(row.draft_key) or force)
            audit={}
            counts=process(db,user,row,image_id,table,auto=automatic,reextract=force or old is not None,
                           audit=audit,old_table=old)
            progress.phase('saving')
            table['processing_seconds'] = max(.1, round(monotonic() - started, 1))
            log_event(row,user,image_id,'重新提取' if force else '提取',table=table,counts=counts,
                      operation_id=str(operation_id) if operation_id else None,
                      filename=row.results.get('_upload_names', {}).get(str(image_id)),
                      matching=matching_result(row,image_id,automatic,audit),**audit)
            if force:
                row.revision+=1
            archive_ready(row)
            from incoming_assignments import commit_image
            commit_image(db,row,image_id,actor=user,auto_threads=True)
            results = row.results
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        import logging
        logging.getLogger(__name__).exception('进账核对或保存异常 image=%s',image_id)
        # 提交后的响应故障不能误报核对失败，也不能覆盖另一次操作。
        current=lookup(lock=True)
        pending=(current.results.get('_pending_ocr') or {}).get(str(image_id))
        if not pending or pending['token']!=checkpoint['token']:
            raise
        message='截图识别结果已保存，进账核对未完成。请重试本张截图，将复用识别结果。'
        failure(message)
        raise HTTPException(422,message) from exc
    return public_results(results)


@router.post('/{key}/{uid}/match/{image_id}')
def match_image(key:str, uid:UUID, image_id:UUID, revision:int, db=Depends(get_db), user=Depends(write),
                operation_id:UUID|None=None):
    from incoming_payments import needs_column_recovery, process, lock
    check_account(key)
    if not can_manage_hr(db,user):
        raise HTTPException(403,'仅行政与财务部人员可手动发起匹配')
    lock(db)
    row=db.query(Receipt).filter_by(id=uid,account=key).with_for_update().first()
    if not row or image_id not in screenshots.references(row.content) or row.revision!=revision:
        raise HTTPException(409,'存档已更新或删除，请刷新后重试')
    table=row.results.get(str(image_id))
    if key not in ('sz_pa_mobile','sz_pa_web') and not can_auto_match(key,table):
        raise HTTPException(422,'本账户请在进账核对中人工匹配')
    # 旧版将收支合在同一列。只凭已保存的金额无法判断方向，必须重新读取原图坐标。
    if (not isinstance(table,dict) or not table.get('rows')
            or key=='sz_pa_web' and table.get('layout')!='pingan_web'
            or key in ('gz_gf','sh_gf') and needs_column_recovery(table)):
        return ocr(key,uid,image_id,revision,db,user,force=True,operation_id=operation_id)
    if not can_auto_match(key,table):
        raise HTTPException(422,'请检查截图格式，使用再次提取或人工匹配')
    keep_original(row,image_id)
    audit={}
    counts=process(db,user,row,image_id,table,auto=True,reextract=True,match_only=True,audit=audit)
    log_event(row,user,image_id,'匹配',counts=counts,matching=matching_result(row,image_id,True,audit),
              operation_id=str(operation_id) if operation_id else None,**audit)
    row.revision+=1
    from incoming_assignments import commit_image
    commit_image(db,row,image_id,actor=user,auto_threads=True)
    return public_results(row.results)


@router.post('/{key}/{uid}/confirm')
def confirm(key:str, uid:UUID, revision:int, db=Depends(get_db), user=Depends(write)):
    if not can_manage_hr(db,user):
        raise HTTPException(403,'仅行政与财务部人员可确认付款')
    row = draft(db,key,uid,revision)
    if not screenshots.references(row.content):
        raise HTTPException(422,'请先上传收款截图')
    row.confirmed_by = user.id
    row.confirmed_name = user.full_name or user.username
    row.confirmed_at = now()
    row.draft_key = None
    row.revision += 1
    db.commit()
    return serialize(row)

def _iso_time(value):
    if isinstance(value, str) and value:
        try:
            return api_time(datetime.fromisoformat(value)).isoformat()
        except ValueError:
            return None
    return None


def _extracted_at(entry, results, fallback):
    """提取时间以原表为准。仅重新匹配、人工确认或取消不改变所属批次。"""
    if entry['line'] < 0 and not entry.get('source_line'):
        return None  # 同图手工新增的流水不属于 OCR 批次。
    image = entry['image']
    stored = _iso_time(entry.get('extracted_at'))
    if stored:
        return stored
    times = []
    source = entry.get('source_event')
    events = results.get('_events', [])
    if entry.get('source_line') or source is not None:
        # 再提取后移入历史的行不能采用当前图片的新时间。
        if isinstance(source, int) and 0 <= source < len(events) and events[source].get('image') == image:
            event = events[source]
            table = event.get('table')
            times.extend([table.get('read_at') if isinstance(table, dict) else None, event.get('at')])
        times.append(entry.get('processed_at'))
    else:
        table = results.get(image)
        if isinstance(table, dict):
            times.append(table.get('read_at'))
        times.extend(e.get('at') for e in reversed(events)
                     if e.get('image') == image and e.get('action') in ('提取','重新提取','原存档'))
    times.append(results.get('_archived_at'))
    for value in times:
        if stamp := _iso_time(value):
            return stamp
    return api_time(fallback).isoformat()


def _receipt_events(db):
    """展开审计事件，保留原始下标。列表只需事件元数据，无需返回各版原表。"""
    from sqlalchemy import column, true
    if db.get_bind().dialect.name == 'sqlite':
        events = func.json_each(Receipt.results, '$._events').table_valued('key',column('value',JSON))
        position = events.c.key
        has_table = func.json_type(events.c.value, '$.table') == 'object'
    else:
        events = func.json_array_elements(Receipt.results['_events']).table_valued(
            column('value',JSON),with_ordinality='n').render_derived()
        position = events.c.n - 1
        has_table = func.json_typeof(events.c.value['table']) == 'object'
    query = db.query(Receipt.id,Receipt.account,position).select_from(Receipt).join(events,true())
    return query, events.c.value, position, has_table


def _event_metadata(db, owners=None):
    query, event, _, has_table = _receipt_events(db)
    query = query.add_columns(event['image'].as_string(),event['action'].as_string(),
                              event['at'].as_string(),has_table,event['table']['read_at'].as_string())
    if owners is None:
        query = query.add_columns(event['actor'].as_string(),event['overwrites'],
                                  event['matching']['unparsed'].as_integer())
    else:
        query = query.filter(Receipt.id.in_(owners))
    for uid,account,index,image,action,at,table,read_at,*detail in query.yield_per(100):
        meta = dict(image=image,action=action,at=at)
        if table:
            meta['table'] = dict(read_at=read_at)
        if detail:
            meta.update(actor=detail[0],overwrites=detail[1],unparsed=detail[2])
        yield uid,account,index,meta


def _current_tables(db):
    from sqlalchemy import column, true
    images = func.json_each(Receipt.results).table_valued(column('key',String),column('value',JSON))
    query = db.query(Receipt.id,Receipt.account,images.c.key).select_from(Receipt).join(images,true())
    return query,images.c.key,images.c.value


def _legacy_extraction_times(db, legacy):
    owners = list(legacy)
    for start in range(0,len(owners),100):
        batch = owners[start:start+100]
        metadata = {uid:dict(_events=[],_archived_at=stamp,fallback=confirmed or created)
                    for uid,stamp,confirmed,created in db.query(
                        Receipt.id,Receipt.results['_archived_at'].as_string(),Receipt.confirmed_at,
                        Receipt.created_at).filter(Receipt.id.in_(batch))}
        for uid,_,index,event in _event_metadata(db,batch):
            events = metadata[uid]['_events']
            while len(events)<=index:
                events.append({})
            events[index] = event
        query,key,table = _current_tables(db)
        for uid,_,image,stamp in query.add_columns(table['read_at'].as_string()).filter(
                Receipt.id.in_(batch),key.in_({r['image'] for uid in batch for r in legacy[uid]})):
            metadata[uid][image] = dict(read_at=stamp)
        for uid,results in metadata.items():
            for entry in legacy[uid]:
                entry['extracted_at'] = _extracted_at(entry,results,results['fallback'])


def _overwritten_rows(db, day, *, current=None):
    """按原提取日投影覆盖前的快照。不要将这些只读行加入付款索引或当前批次。"""
    sources = defaultdict(list)
    changes = []
    unparsed, failed, actors = set(), {}, {}
    # 仅在按提取日或查询核对汇总时读审计记录。事件序号为整份凭证中的原始下标。
    for uid,account,index,event in _event_metadata(db):
        uid = str(uid)
        image = event.get('image')
        at = _iso_time(event.get('at'))
        table = event.get('table')
        if isinstance(table,dict) and event.get('action') in ('原存档','提取','重新提取'):
            stamp = _iso_time(table.get('read_at')) or at
            if stamp:
                sources[account,uid,image].append((index,stamp))
                actors[uid,index] = event.get('actor')
                if event.get('unparsed'):
                    unparsed.add((uid,index))
        elif event.get('action')=='提取失败' and at:
            failed[uid,image] = max(at,failed.get((uid,image),''))
        for record in event.get('overwrites') or []:
            before = record.get('before') or {}
            extracted = _iso_time(before.get('extracted_at'))
            if day and extracted and extracted[:10]!=day:
                continue
            changes.append((account,uid,image,index,at,event.get('actor'),record,extracted))
    for items in sources.values():
        items.sort()
    represented = set()
    for account,uid,image,index,at,actor,record,extracted in changes:
        before = record.get('before') or {}
        owner = record.get('previous_receipt') or uid
        old_image = record.get('previous_image') or before.get('image')
        line = before.get('source_line') or record.get('previous_line',before.get('line'))
        if not old_image or line is None or line < 0:
            continue
        source = None
        for i,stamp in reversed(sources.get((account,owner,old_image),())):
            if owner==uid and i>=index or at and stamp>at:
                continue
            if before.get('source_event') is not None:
                if before['source_event']!=i:
                    continue
            elif extracted and stamp!=extracted:
                continue
            source = i
            extracted = extracted or stamp
            break
        # 老凭证可能只有当时的流水和原行文字。绝不借用新截图的提取日期或原表。
        extracted = extracted or _iso_time(before.get('processed_at'))
        if day and (not extracted or extracted[:10]!=day):
            continue
        represented.add((owner,old_image,extracted))
        yield dict(before, archived_override=True, account=account, receipt=owner, image=old_image,
                   line=line, source_event=source, extracted_at=extracted, overwritten_at=at,
                   overwritten_by=actor, replacement_receipt=uid, replacement_image=image,
                   replacement_line=record.get('line'),replacement_transaction_no=record.get('transaction_no'),
                   original_cells=[c.get('text','') for c in record.get('cells') or []])
    if current is None:
        return
    # 无有效流水时只有第 0 行占位，不会写入逐行覆盖快照。补齐有明确提取记录的旧批次。
    visible = set()
    for row in current:
        uid,image = row['receipt'],row['image']
        visible.add((uid,image))
        if row['line']==0 and not row.get('extracted_at'):
            versions = sources.get((row['account'],uid,image))
            if versions:
                row.update(extracted_at=versions[-1][1],reason='未识别有效进账，请核对原表')
            elif (uid,image) in failed:
                row.update(extracted_at=failed[uid,image],reason='提取失败，请重新提取',extraction_failed=True)
        represented.add((uid,image,row.get('extracted_at')))
    for (account,uid,image),versions in sources.items():
        if (uid,image) not in visible:
            continue
        for (index,stamp),(next_index,next_stamp) in zip(versions,versions[1:]):
            if ((uid,index) not in unparsed or (uid,image,stamp) in represented
                    or day and stamp[:10]!=day):
                continue
            yield dict(archived_override=True,account=account,receipt=uid,image=image,line=0,
                       source_event=index,extracted_at=stamp,overwritten_at=next_stamp,
                       overwritten_by=actors.get((uid,next_index)),replacement_receipt=uid,
                       replacement_image=image,replacement_line=None,original_cells=[],
                       reason='原批次未识别有效进账，请核对原表')


def _legacy_remarks(db,rows):
    """按提取版本补显户名候选、日期、疑似收入、备注和账户，不修改原记录或付款。"""
    from sqlalchemy import tuple_
    from incoming_payments import clean, parse
    from payment_screenshot_table import bank_fields, unclear_income_label
    from receipt_amount import amount as receipt_amount
    from payment_receipt_remarks import attach_remarks
    from payment_receipt_accounts import attach_accounts
    current, history = defaultdict(list), defaultdict(list)

    def merged_amounts(table):
        """旧版广发收支共用一个格。只读本格，单个无符号数字不代表收入。"""
        columns = None
        for line,row in enumerate(table['rows'],1):
            cells = [clean(c.get('text')) for c in row]
            fields = [bank_fields(c) for c in cells]
            labels = [label for group in fields for label in group]
            if '对方户名' in labels or '交易时间' in labels and '收入' in labels:
                columns = None
                if (labels.count('收入')==labels.count('支出')==1 and labels.count('币种')<=1
                        and ('币种' not in labels or ['币种'] in fields)
                        and not any(unclear_income_label(c) for c in cells)
                        and all(c.get('colspan',1)==c.get('rowspan',1)==1 for c in row)):
                    for i,group in enumerate(fields):
                        if group in (['收入','支出'],['支出','收入']):
                            columns = (len(cells),i,fields.index(['币种']) if ['币种'] in fields else None)
                continue
            if not columns or len(row)!=columns[0] or any(
                    c.get('colspan',1)!=1 or c.get('rowspan',1)!=1 for c in row):
                continue
            _,i,currency = columns
            if currency is not None and cells[currency] not in ('CNY','人民币','人民币元','RMB'):
                continue
            value = receipt_amount(str(row[i].get('text') or ''))
            if value:
                yield line, ('possible_income' if '+' in cells[i] else 'unverified_amount', value)

    def has_amount(entry):
        return any(entry.get(k) for k in ('amount','possible_income','unverified_amount'))

    def needs_bank_row(entry):
        return ((not entry.get('at') or not has_amount(entry))
                and not entry.get('recognition_issue')
                and not (entry.get('target') or entry.get('manual_input') or entry.get('manual_edit'))
                and entry.get('account') in ('gz_gf','sh_gf','sz_pa_web','sz_pa_mobile')
                and entry.get('reason') in ('请核实收支列及金额','请核对表头、交易时间、币种及收入金额',
                                            '请核实平安手机流水的账号、币种和收入金额'))
    def needs_fragments(entry):
        if (not entry.get('reason') or entry['reason']=='待人工录入流水' or
                any(entry.get(k) for k in ('target','manual_input','manual_edit','fingerprint','excluded'))):
            return False
        evidence = next((entry[k] for k in ('shop_evidence','icbc_evidence','boc_evidence','abc_evidence')
                         if isinstance(entry.get(k),dict)), {})
        stamp = evidence.get('time')
        if isinstance(stamp,list):
            stamp = any(item.get('text') for item in stamp if isinstance(item,dict))
        missing_time = not (entry.get('at') or stamp or 'ocr_time_text' in entry)
        missing_amount = not (has_amount(entry) or entry.get('ocr_income') or evidence or 'ocr_amount_text' in entry)
        return missing_time or missing_amount

    def needs_payer_candidates(entry):
        return (entry.get('payer_review') and entry.get('payer')
                and not any(entry.get(k) for k in ('target','manual_input','manual_edit','excluded')))

    for entry in rows:
        if ('transaction_remark_items' in entry and 'transaction_fields' in entry
                and not needs_bank_row(entry) and not needs_payer_candidates(entry) and not needs_fragments(entry)):
            continue
        line = entry.get('source_line') or entry['line']
        if line<=0:
            continue
        source = entry.get('source_event')
        if source is not None or entry.get('archived_override') or entry.get('source_line'):
            # 原版本缺失时不沿用同一张图片后来提取的新内容。
            if isinstance(source,int) and source>=0:
                history[UUID(entry['receipt']),source].append(entry)
        else:
            current[UUID(entry['receipt']),entry['image']].append(entry)

    for groups in (current,history):
        keys = list(groups)
        for start in range(0,len(keys),100):
            batch = keys[start:start+100]
            if groups is current:
                query,key,table = _current_tables(db)
                query = query.add_columns(key,table)
            else:
                query,event,key,_ = _receipt_events(db)
                query = query.add_columns(event['image'].as_string(),event['table']).filter(
                    event['action'].as_string().in_(('原存档','提取','重新提取')))
            # 先用凭证主键缩小范围，避免为每一批都展开整张表的 JSON。
            query = query.filter(Receipt.id.in_({uid for uid,_ in batch}),tuple_(Receipt.id,key).in_(batch))
            for uid,account,version,image,table in query.yield_per(20):
                if not isinstance(table,dict) or not table.get('rows'):
                    continue
                stamp = _iso_time(table.get('read_at'))
                targets = [e for e in groups[uid,version] if e['account']==account and e['image']==image
                           and (not stamp or not e.get('extracted_at') or stamp==e['extracted_at'])]
                if not targets:
                    continue
                # 仅展示同一提取版本、同一行、同一初读户名的复读结果，不替换核对或入账依据。
                for e in targets:
                    if not needs_payer_candidates(e):
                        continue
                    line = e.get('source_line') or e['line']
                    if 0 < line <= len(table['rows']):
                        for cell in table['rows'][line-1]:
                            if cell.get('ocr_candidates') and clean(cell.get('text')) == clean(e['payer']):
                                e['payer_candidates'] = list(dict.fromkeys(cell['ocr_candidates']))
                                break
                # 旧记录只补展示原文，不改变交易时间、入账金额或核对结果。
                fragments = [e for e in targets if needs_fragments(e)]
                if fragments and can_auto_match(account,table):
                    from icbc_matching import mobile_parser
                    parser = mobile_parser(account) or parse
                    evidence = {r['line']:r for r in parser(table)}
                    for entry in fragments:
                        source = evidence.get(entry.get('source_line') or entry['line'], {})
                        for key in ('ocr_time_text','ocr_amount_text','ocr_payer_text'):
                            if source.get(key):
                                entry.setdefault(key,source[key])
                pending = [e for e in targets if needs_bank_row(e)]
                if pending:
                    parsed = {r['line']:r for r in parse(table)}
                    merged = dict(merged_amounts(table)) if account in ('gz_gf','sh_gf') else {}
                    for e in pending:
                        line = e.get('source_line') or e['line']
                        source = parsed.get(line)
                        if not source or source.get('payer')!=e.get('payer'):
                            continue
                        if source.get('recognition_issue'):
                            e['recognition_issue'] = source['recognition_issue']
                        if not source.get('at'):
                            continue
                        if not e.get('at'):
                            e.update(at=source['at'],date_only=source.get('date_only',False))
                        # 只投影同一版本、同一行的原文收入，不复制入账金额、指纹或匹配关系。
                        if (not e.get('payer') or has_amount(e)
                                or _iso_time(e['at'])!=source['at'] or (e.get('currency') or 'CNY')!='CNY'
                                or any(e.get(k) and e[k]!=source.get(k) for k in ('serial','counterparty'))):
                            continue
                        # 收支冲突时只保留原表的收入栏作为历史归组证据，不传给付款查重或自动核对。
                        if source.get('ocr_income'):
                            e['ocr_income'] = source['ocr_income']
                        if income := source.get('possible_income') or source.get('amount'):
                            e['possible_income'] = income
                        elif line in merged:
                            field,value = merged[line]
                            e[field] = value
                entries = [dict(line=e.get('source_line') or e['line'],payer=e.get('payer'),counterparty=e.get('counterparty')) for e in targets]
                automatic = can_auto_match(account,table) and not any(e.get('reason')=='待人工录入流水' for e in targets)
                attach_remarks(table,entries,auto=automatic,account=account)
                attach_accounts(table,entries,auto=automatic,account=account)
                for target,entry in zip(targets,entries):
                    for text,items in (('transaction_remark','transaction_remark_items'),('transaction_accounts','transaction_fields')):
                        if target.setdefault(text,entry[text])==entry[text]:
                            target.setdefault(items,entry[items])
    for entry in rows:
        entry.setdefault('transaction_remark','')
        entry.setdefault('transaction_accounts','')


def _summary_status(row):
    """匹配状态与是否已被覆盖分开，便于查询覆盖前的核对结果。"""
    from icbc_matching import PENDING, PERSONAL
    reason = row.get('reason') or ''
    if row.get('excluded'):
        return '已剔除'
    if row.get('legacy_project'):
        return '新系统以前的项目'
    if row.get('target'):
        if row.get('registered_link') and reason==PENDING:
            return PENDING
        if reason:
            return '需人工核对'
        if row.get('match_origin') == 'manual' or row.get('reviewer') or '人工核对' in (row.get('resolution') or ''):
            return '人工已核对'
        return '系统已成功核对（可能需退定金）' if row['target'].get('possible_deposit_refund') else '系统已成功核对'
    if row.get('resolution')=='已取消核对':
        return '已取消'
    if row.get('duplicate_payment'):
        return '重复流水'
    if row.get('name_review') or row.get('short_name_review') or row.get('progress_review') or row.get('amount_review') or row.get('unverified_amount') or row.get('sub_client_review') or row.get('payer_review') or row.get('possible_income'):
        return '需人工核对'
    if row.get('account') in PERSONAL and (row.get('fingerprint') or
            any(v for k,v in row.items() if k.endswith('_evidence'))):
        return '需人工核对'
    if not row.get('fingerprint'):
        return '识别异常，待核实'
    if row.get('similar') or row.get('recheck_conflict'):
        return '需人工核对'
    if row.get('no_projects') or '系统中没有该客户的项目' in reason:
        return '客户无项目'
    return '未匹配结算单元' if row.get('matched_client') or '结算' in reason else '未匹配客户'


def _summary_fields(row):
    from incoming_payments import MODULES
    target = row.get('target') or row.get('removed_target') or {}
    module = target.get('module') or str(target.get('key') or '').split(':',1)[0]
    # 撤销人、操作截图的人及说明订正人不一定是原核对人。
    match = row if row.get('target') else next((r for r in reversed(row.get('history') or [])
                                               if target and r.get('target')==target), None)
    origin = ''
    if match:
        manual = bool(match.get('reviewer') or match.get('amount_only')
                      or '人工核对' in (match.get('resolution') or ''))
        origin = 'manual' if manual else 'system'
    row.update(screenshot_id=str(row['image'])[:8],match_module=module if module in MODULES else '',
               match_origin=origin)
    row['match_status'] = _summary_status(row)


def _unparsed_times(db, rows):
    """旧版有原表但无流水时只查原表提取时间。尚未提取的图片不使用上传时间顶替。"""
    from sqlalchemy import tuple_
    missing = {(UUID(row['receipt']),row['image']):row for row in rows
               if not row.get('extracted_at') and row['line']==0}
    keys = list(missing)
    for start in range(0,len(keys),100):
        batch = keys[start:start+100]
        query,key,table = _current_tables(db)
        for uid,_,image,stamp in query.add_columns(table['read_at'].as_string()).filter(
                Receipt.id.in_({uid for uid,_ in batch}),tuple_(Receipt.id,key).in_(batch)):
            if stamp := _iso_time(stamp):
                missing[uid,image].update(extracted_at=stamp,reason='未识别有效进账，请核对原表')


def _saved_incoming(db, user):
    # 只投影存档流水和图片引用，避免读取整份 OCR 原表、事件历史或实时业务台账。
    from incoming_payments import KEY, numbered_entries
    from incoming_assignments import decorate_rows
    rows = []
    from incoming_comparisons import display_update
    for uid, account, content, entries, replaced, updates in db.query(
            Receipt.id, Receipt.account, Receipt.content, Receipt.results[KEY], Receipt.results['_replaced'],
            Receipt.results['_comparison_details']['_display']):
        receipt = str(uid)
        images = set()
        for entry in numbered_entries(entries,replaced):
            images.add(entry['image'])
            if fields := display_update(entry,updates):
                entry['display_update'] = fields
            rows.append(dict(entry, receipt=receipt, account=account))
        for image in screenshots.references(content):
            if str(image) not in images and str(image) not in (replaced or {}):
                rows.append(dict(receipt=receipt, account=account, image=str(image), line=0,
                                 extracted_at=None, reason='待人工录入流水'))
    decorate_rows(db, rows, user, saved_only=True)
    for row in rows:
        _summary_fields(row)
    return sorted(rows, key=lambda r: (r.get('extracted_at') or '', r['receipt'], r['image'], -r['line']), reverse=True)


@router.get('/gz_gf/incoming')
def incoming(db=Depends(get_db),user=Depends(read),extraction_day:date|None=None,include_overwritten:bool=False,
             saved_only:bool=False):
    if saved_only:
        return _saved_incoming(db, user)
    from incoming_payments import incoming_display_rows, records, show_duplicate_payments
    rows=[dict(entry) for entry in incoming_display_rows(db)]
    # 只对旧记录取原表推断时间，避免每次刷新都传输全部历史 OCR 结果。
    legacy=defaultdict(list)
    for entry in rows:
        if entry['line'] < 0 and not entry.get('source_line'):
            entry['extracted_at']=None
        elif stamp := _iso_time(entry.get('extracted_at')):
            entry['extracted_at']=stamp
        else:
            legacy[UUID(entry['receipt'])].append(entry)
    if legacy:
        _legacy_extraction_times(db,legacy)
    known={(r['receipt'],r.get('image')) for r in rows}
    for uid,key,content,replaced in db.query(Receipt.id,Receipt.account,Receipt.content,Receipt.results['_replaced']):
        for image in screenshots.references(content):
            if (str(uid),str(image)) not in known and str(image) not in (replaced or {}):
                rows.append(dict(receipt=str(uid),account=key,image=str(image),line=0,extracted_at=None,reason='待人工录入流水'))
    day = str(extraction_day) if extraction_day else None
    if include_overwritten:
        _unparsed_times(db,rows)
    if day or include_overwritten:
        history = list(_overwritten_rows(db,day,current=rows if include_overwritten else None))
        if day:
            rows = [r for r in rows if (r.get('extracted_at') or '')[:10]==day]
        rows.extend(history)
    _legacy_remarks(db,rows)
    show_duplicate_payments(rows, records(db))
    from incoming_assignments import decorate_rows
    decorate_rows(db, rows, user)
    from incoming_comparisons import attach_display_updates
    attach_display_updates(db,rows)
    for row in rows:
        _summary_fields(row)
    if day or include_overwritten:
        return sorted(rows,key=lambda r:(r.get('extracted_at') or '',r['receipt'],r['image'],-r['line']),reverse=True)
    return sorted(rows,key=lambda r:(bool(r.get('reason')),r.get('at','')),reverse=True)


@router.get('/reconciliation/paid-notices')
def paid_notices(db=Depends(get_db),user=Depends(read),include_amount:bool=False):
    from incoming_payments import paid_notices as load
    return load(db,user,include_amount=include_amount)


@router.get('/reconciliation/payment-status')
def payment_status(db=Depends(get_db),user=Depends(read)):
    """按结算单元查未登记、按实收明细查待核对，不生成银行流水。"""
    from decimal import Decimal
    from incoming_payments import candidates, records
    from icbc_payment_plans import payment_plans

    units = candidates(db,user,summary=True)
    from incoming_proof_match import occupied_payments
    links, booked = [], set()
    for row in records(db):
        if not row.get('target') or row.get('excluded') or row.get('archived_override'):
            continue
        booked.add(row['target'].get('key'))
        if row.get('registered_link'):
            links.append(row)

    def fields(unit):
        return {k: unit.get(k) for k in ('key','module','clientName','clientId','orderNo','projectName',
                                         'label','period','balances','paymentMethod')}

    result = []
    seen = set()
    plans = payment_plans(db,units,include_incomplete=True)
    linked = occupied_payments(links,plans)
    for payment in plans:
        unit = payment['unit']
        booked.add(unit['key'])
        uid = payment['payment_id']
        if uid in linked or uid in seen:
            continue
        seen.add(uid)
        result.append(dict(fields(unit),status='已人工登记付款（待流水进账核对）',
                           **{k:payment.get(k) for k in ('stage','stage_label','method','currency','amount','start_date','end_date')}))
    for unit in units:
        if unit['key'] not in booked and not unit['full'] and not any(
                Decimal(str(balance.get('received') or 0)) > 0 for balance in unit.get('balances',[])):
            result.append(dict(fields(unit),status='未登记付款'))
    return result


@router.get('/reconciliation/outstanding')
def outstanding(db=Depends(get_db),user=Depends(read)):
    from incoming_payments import candidates
    return [o for o in candidates(db,user,summary=True) if not o['full']]


from incoming_candidate_pages import CandidatePage, SIZE as CANDIDATE_SIZE


class UnitSearch(BaseModel):
    offset: int | None = Field(None, ge=0, multiple_of=CANDIDATE_SIZE)
    keyword: str = Field(min_length=1,max_length=250)
    currency: Literal['CNY','USD','EUR'] = 'CNY'
    amount: str | None = Field(None,max_length=32,pattern=r'^[0-9]{1,12}(?:\.[0-9]{1,2})?$')
    at: datetime | None = None


@router.post('/reconciliation/search')
def search_receipt_units(data:UnitSearch,db=Depends(get_db),user=Depends(write)):
    from incoming_search import search_units
    if not can_manage_hr(db,user):
        raise HTTPException(403,'仅行政与财务部人员可查询进账匹配项目')
    units = search_units(db,user,data.keyword.strip(),currency=data.currency,
                        at=api_time(data.at).isoformat() if data.at else None,amount=data.amount)
    if data.offset is None:
        return units
    return dict(items=units[data.offset:data.offset+CANDIDATE_SIZE], total=len(units))


class Review(BaseModel):
    candidate_client: UUID | None = None
    bind_payer: bool = False
    candidate_page: CandidatePage | None = None
    retry_fingerprint: str | None = None
    registration_only: bool = False
    proof_clock: bool = False
    include_paid: bool = False
    confirm_amount_only: bool = False
    amount_client_id: UUID | None = None
    action: Literal['review','options','manual','retry','cancel','exclude','restore']='review'
    stage: Literal['full','deposit','mid','final']='full'
    mid_no: int | None = Field(None, gt=0, strict=True)
    match_note: str = Field('',max_length=1000)
    difference_reason: str = Field('',max_length=1000)
    payer: str = Field('',max_length=250)
    amount: str = Field('',max_length=32)
    currency: Literal['CNY','USD','EUR',''] = ''
    at: str = Field('',max_length=32)
    match_name: str = Field('',max_length=250)
    signature: str = ''
    choice: str | None = None
    version: str = ''


def _review_receipt(db,user,uid,key,*,writing):
    from incoming_payments import lock
    if not can_manage_hr(db,user):
        raise HTTPException(403,'仅行政与财务部人员可确认或调整进账')
    query=db.query(Receipt).filter_by(id=uid,account=key).populate_existing()
    if writing:
        lock(db)
        query=query.with_for_update()
    receipt=query.first()
    if not receipt:
        raise HTTPException(404,'收款截图不存在')
    return receipt


class ReceiptDetailField(BaseModel):
    label: str = Field(min_length=1,max_length=80)
    value: str = Field(max_length=2000)


class ReceiptCorrection(BaseModel):
    version: str = Field(max_length=48)
    fingerprint: str = Field('',max_length=64)
    cancel_match: bool = False
    payer: str | None = Field(None,max_length=250)
    counterparty: str | None = Field(None,max_length=250)
    amount: str | None = Field(None,max_length=32)
    transaction_fields: list[ReceiptDetailField] | None = Field(None,max_length=100)
    transaction_remark_items: list[ReceiptDetailField] | None = Field(None,max_length=100)


@router.patch('/{key}/{uid}/incoming/{image}/{line}')
def edit_receipt_entry(key:str,uid:UUID,image:UUID,line:int,data:ReceiptCorrection,db=Depends(get_db),user=Depends(write)):
    from incoming_edit import edit_entry
    check_account(key)
    receipt=_review_receipt(db,user,uid,key,writing=True)
    values=data.model_dump(exclude={'version','fingerprint'},exclude_none=True)
    edit_entry(db,user,receipt,image,line,version=data.version,fingerprint=data.fingerprint,values=values)
    from incoming_assignments import commit_image
    commit_image(db,receipt,image,actor=user)
    return dict(revision=receipt.revision)


@router.post('/{key}/{uid}/incoming/{image}/{line}')
def review_payment(uid:UUID,image:UUID,line:int,data:Review,db=Depends(get_db),user=Depends(write),key:str='gz_gf',
                   batch_id:UUID|None=None):
    from incoming_payments import review
    writing = data.action != 'options'
    receipt=_review_receipt(db,user,uid,key,writing=writing)
    with ledger_batch(db,user,'retry',batch_id if data.action=='retry' else None):
        result=review(db,user,receipt,image,line,**data.model_dump())
    if data.action=='retry' and result.get('retry_only'):
        if result.get('comparison_ref'):
            db.commit()
        return result
    if data.action in ('manual','review') and result.get('target') and not result.get('reason'):
        from incoming_assignments import commit_confirmation
        commit_confirmation(db,receipt,image,line,user)
    elif writing:
        from incoming_assignments import commit_image
        commit_image(db,receipt,image,actor=user,only_line=line if data.action=='retry' else None,
                     auto_threads=data.action=='retry')
    return result


class BatchLine(BaseModel):
    line: int
    version: str
    fingerprint: str = ''


class BatchExclude(BaseModel):
    extracted_at: str = Field(min_length=1, max_length=40)
    lines: list[BatchLine] = Field(min_length=1)


@router.post('/{key}/{uid}/incoming-batch/{image}/exclude')
def exclude_batch(key:str,uid:UUID,image:UUID,data:BatchExclude,db=Depends(get_db),user=Depends(write)):
    from incoming_payments import KEY, clear_amount_selection, refresh
    receipt=_review_receipt(db,user,uid,key,writing=True)
    entries=list(receipt.results.get(KEY,[]))
    batch=[(i,r) for i,r in enumerate(entries) if r['image']==str(image) and not r.get('excluded')
           and _extracted_at(r,receipt.results,receipt.confirmed_at or receipt.created_at)==data.extracted_at]
    # 先核对整批，再一次写入。数量相同但行号、内容或付款状态变化时也拒绝。
    expected={(r.line,r.version,r.fingerprint) for r in data.lines}
    actual={(r['line'],max(r.get('reviewed_at') or '',r.get('edited_at') or '') or r.get('processed_at') or '',r.get('fingerprint') or '')
            for _,r in batch}
    if expected!=actual or len(expected)!=len(data.lines) or len(actual)!=len(batch):
        raise HTTPException(409,'提取批次或核对记录已变化，请刷新后确认整批行数')
    removed_at=now().isoformat()
    unmatched=sum(bool(r.get('target')) for _,r in batch)
    for i,r in batch:
        old={k:v for k,v in r.items() if k not in ('history','options')}
        entries[i]=dict(r,target=None,removed_target=r.get('target'),reason='人工剔除',
                        resolution='人工剔除',excluded=True,batch_removed=True,
                        options=[],match_note='',difference_reason='',extracted_at=data.extracted_at,
                        reviewer=user.full_name or user.username,reviewer_id=str(user.id),reviewed_at=removed_at,
                        history=[*r.get('history',[]),old])
        entries[i].pop('duplicate_detected_at',None)
        entries[i].pop('match_details',None)
        if entries[i].pop('registered_link',None):
            entries[i].pop('match_name',None)
            entries[i].pop('matched_client',None)
        clear_amount_selection(entries[i])
    receipt.results={**receipt.results,KEY:entries}
    log_event(receipt,user,image,'整批删除',extracted_at=data.extracted_at,
              lines=[r['line'] for _,r in batch],removed=len(batch),unmatched=unmatched)
    receipt.revision+=1
    revision=receipt.revision
    refresh(db)
    from incoming_assignments import commit_image
    commit_image(db,receipt,image,actor=user)
    return dict(removed=len(batch),unmatched=unmatched,revision=revision)


@router.get('/{key}/{uid}/source/{image}')
def source_table(uid:UUID,image:UUID,db=Depends(get_db),user=Depends(read),key:str='gz_gf',line:int|None=None,
                 event_index:int|None=None):
    receipt=db.query(Receipt).filter_by(id=uid,account=key).first()
    if not receipt or str(image) not in receipt.results or (image not in screenshots.references(receipt.content)
            and not any(r['image']==str(image) for r in receipt.results.get('_incoming',[]))):
        raise HTTPException(404,'未找到进账原表')
    if event_index is not None:
        events = receipt.results.get('_events',[])
        event = events[event_index] if 0<=event_index<len(events) else {}
        if (event.get('image')!=str(image) or event.get('action') not in ('原存档','提取','重新提取')
                or not isinstance(event.get('table'),dict) or not event['table'].get('rows')):
            raise HTTPException(404,'找不到该次提取的原表，请查看覆盖前的行内容')
        return event['table']
    if line is not None:
        row=next((r for r in receipt.results.get('_incoming',[]) if r['image']==str(image) and r['line']==line),None)
        if row and row.get('source_event') is not None:
            return receipt.results['_events'][row['source_event']]['table']
    return receipt.results[str(image)]
