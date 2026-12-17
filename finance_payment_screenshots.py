"""四类财务共用的收款凭证。确认后归档，每个账户最多一份在编记录。"""
import json
from typing import Literal
import os
import subprocess
import sys
from pathlib import Path
from io import BytesIO
from threading import Timer
from time import monotonic
import payment_screenshot_progress as progress
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, Index, Integer, JSON, String, Text, Uuid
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
router = APIRouter(prefix='/finance-payment-screenshots', tags=['付款截图'])
write = require_any_permission('projects:write','finance:write')
read = require_any_permission('projects:read','finance:read','projects:write','finance:write')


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


def check_account(key):
    if not any(key in group for group in ACCOUNTS.values()):
        raise HTTPException(404, '收款账户不存在')


def serialize(row):
    return dict(id=str(row.id), revision=row.revision, content=row.content, results=row.results,
                confirmed_name=row.confirmed_name, confirmed_at=api_time(row.confirmed_at))


@router.get('')
def index(db=Depends(get_db), user=Depends(read)):
    permissions = set(get_user_permission_codes(db,user.id))
    editable = bool(permissions & {'*','projects:write','finance:write'})
    drafts = {r.account:serialize(r) for r in db.query(Receipt).filter(Receipt.draft_key.isnot(None))}
    return dict(groups=ACCOUNTS, drafts=drafts, can_write=editable, can_confirm=editable and can_manage_hr(db,user))


@router.get('/{key}')
def history(key:str, skip:int=Query(0,ge=0), db=Depends(get_db), user=Depends(read)):
    check_account(key)
    records = db.query(Receipt).filter_by(account=key, draft_key=None).order_by(
        Receipt.confirmed_at.desc(), Receipt.id.desc()).offset(skip).limit(10)
    return [serialize(r) for r in records]


def draft(db,key,uid,revision):
    check_account(key)
    row = db.query(Receipt).filter_by(id=uid, account=key, draft_key=key).populate_existing().with_for_update().first()
    if not row or row.revision != revision:
        raise HTTPException(409,'该账户记录已更新或确认，请重新打开核对')
    return row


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
    row = draft(db,key,data.id,data.revision) if data.id else Receipt(
        account=key,draft_key=key,created_by=user.id,revision=0)
    added = ids - screenshots.references(row.content or '')
    if added and db.query(Image).join(Blob,Image.blob_sha256==Blob.sha256).filter(
            Image.id.in_(added), Image.uploaded_by==user.id, Image.retention_kind=='business',
            Blob.content_type.like('image/%')).count()!=len(added):
        raise HTTPException(422,'请上传本人导入的有效截图')
    incoming = (row.results or {}).get('_incoming',[])
    if any(r['image'] not in {str(i) for i in ids} for r in incoming if r.get('target') or r.get('history')):
        raise HTTPException(409,'已关联核对记录的截图须保留，请确认收款后归档')
    row.content = data.content
    row.results = {str(i):row.results[str(i)] for i in ids if str(i) in (row.results or {})}
    if incoming:
        row.results = {**row.results,'_incoming':[r for r in incoming if r['image'] in row.results]}
    row.revision += 1
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409,'已有在编记录，请重新打开核对') from exc
    return serialize(row)


# 隔离 Paddle 原生运行库，限制并发和运行时间，截图只通过管道传入。
def recognize(content, on_phase=None, *, mobile=False):
    try:
        with subprocess.Popen([sys.executable, '-X', 'utf8', '-m', 'payment_screenshot_table', *(['--pingan-mobile'] if mobile else [])],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                cwd=Path(__file__).resolve().parent, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                env={**os.environ,'WORD_COUNT_OCR_ENGINE':'paddleocr','PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK':'True'}) as worker:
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


@router.post('/{key}/{uid}/ocr/{image_id}')
def ocr(key:str, uid:UUID, image_id:UUID, revision:int, db=Depends(get_db), user=Depends(read)):
    from PIL import Image as PILImage
    job_key = (user.id,key,uid,image_id)
    check_account(key)
    writable = bool(set(get_user_permission_codes(db,user.id)) & {'*','projects:write','finance:write'})

    def lookup(lock=False):
        query = db.query(Receipt).filter_by(id=uid, account=key).populate_existing()
        row = (query.with_for_update() if lock else query).first()
        if not row or image_id not in screenshots.references(row.content):
            raise HTTPException(404,'记录中没有该截图')
        if row.revision != revision:
            raise HTTPException(409,'记录已更新，请重新打开核对')
        return row

    row = lookup()
    if isinstance(row.results.get(str(image_id)),dict):
        return row.results
    content = db.query(Blob.content).join(Image,Image.blob_sha256==Blob.sha256).filter(Image.id==image_id).scalar()
    if not content:
        raise HTTPException(404,'找不到截图')
    db.rollback()
    try:
        with PILImage.open(BytesIO(content)) as source:
            pixels = round(source.width*source.height*min(1,2400/max(source.size))**2)
    except (ValueError,OSError,PILImage.DecompressionBombError) as exc:
        raise HTTPException(422,'截图格式无效，请重新上传') from exc
    with progress.queued(job_key,pixels) as job:
        table = recognize(content,job.advance,mobile=True) if key=='sz_pa_mobile' else recognize(content,job.advance)
        table['elapsed_seconds'] = max(.1,round(monotonic()-job.started,1))
    row = lookup(lock=writable)
    if isinstance(row.results.get(str(image_id)),dict):
        return row.results
    results = {**row.results,str(image_id):table}
    # 历史纯文字凭证按需还原。只读用户仅临时查看，不写入缓存。
    if writable:
        row.results = results
        from incoming_payments import process
        automatic = key in ('gz_gf','sh_gf') or key=='sz_pa_mobile' and table.get('layout')=='pingan_mobile'
        process(db,user,row,image_id,table,auto=automatic and bool(row.draft_key))
        results = row.results
        db.commit()
    return results


@router.post('/{key}/{uid}/confirm')
def confirm(key:str, uid:UUID, revision:int, db=Depends(get_db), user=Depends(write)):
    if not can_manage_hr(db,user):
        raise HTTPException(403,'仅行政部人员可确认付款')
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

@router.get('/gz_gf/incoming')
def incoming(db=Depends(get_db),user=Depends(read)):
    from incoming_payments import records
    rows=list(records(db))
    known={(r['receipt'],r.get('image')) for r in rows}
    for uid,key,content in db.query(Receipt.id,Receipt.account,Receipt.content):
        for image in screenshots.references(content):
            if (str(uid),str(image)) not in known:
                rows.append(dict(receipt=str(uid),account=key,image=str(image),line=0,reason='待人工录入流水'))
    return sorted(rows,key=lambda r:(bool(r.get('reason')),r.get('at','')),reverse=True)


@router.get('/reconciliation/outstanding')
def outstanding(db=Depends(get_db),user=Depends(read)):
    from incoming_payments import candidates
    return [o for o in candidates(db,user,summary=True) if not o['full']]


class Review(BaseModel):
    action: Literal['review','options','manual','retry','cancel','exclude','restore']='review'
    stage: Literal['full','deposit','mid','final']='full'
    difference_reason: str = Field('',max_length=1000)
    payer: str = Field('',max_length=250)
    amount: str = Field('',max_length=32)
    at: str = Field('',max_length=32)
    match_name: str = Field('',max_length=250)
    signature: str = ''
    choice: str | None = None
    version: str = ''


@router.post('/{key}/{uid}/incoming/{image}/{line}')
def review_payment(uid:UUID,image:UUID,line:int,data:Review,db=Depends(get_db),user=Depends(write),key:str='gz_gf'):
    from incoming_payments import review
    if not can_manage_hr(db,user):
        raise HTTPException(403,'仅行政部人员可确认或调整进账')
    receipt=db.query(Receipt).filter_by(id=uid,account=key).with_for_update().first()
    if not receipt:
        raise HTTPException(404,'收款截图不存在')
    result=review(db,user,receipt,image,line,**data.model_dump())
    db.commit()
    return result

@router.get('/{key}/{uid}/source/{image}')
def source_table(uid:UUID,image:UUID,db=Depends(get_db),user=Depends(read),key:str='gz_gf'):
    receipt=db.query(Receipt).filter_by(id=uid,account=key).first()
    if not receipt or image not in screenshots.references(receipt.content) or str(image) not in receipt.results:
        raise HTTPException(404,'未找到进账原表')
    return receipt.results[str(image)]
