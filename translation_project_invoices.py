"""共享母订单发票入口：复用财务发票状态与项目单据 JSON，不创建新表。"""
from invoice_status import InvoiceStatus,status_base
import hashlib,json
from uuid import UUID,uuid4
from typing import Literal
from pydantic import BaseModel,Field
from fastapi import HTTPException
from models import TranslationProject,TranslationSubOrder,FinanceRecord,AppUser
from annotation_progress_time import business_now
import translation_document_requirements as documents
import translation_special_settlement as special_settlement


class InvoiceWrite(BaseModel):
    version:str
    invoice_status:InvoiceStatus='unissued'
    proofs:str=Field(default='',max_length=20000)
    receipt_proofs:str=Field(default='',max_length=20000)


class InvoiceCustomerSentWrite(BaseModel):
    sent: bool


def document_invoice(doc):
    return (doc.quotation_data or {}).get('_invoice', {}) if doc else {}


def action_value(actor, moment):
    return {'name': actor.full_name or actor.username, 'at': moment.isoformat()}


def update_document_invoice(doc, invoice, actor_id, moment):
    doc.quotation_data = {**(doc.quotation_data or {}), '_invoice': invoice}
    doc.updated_by = actor_id
    doc.updated_at = moment


def invoice_required(node):
    mode = node.get('effective_billing_tax_mode')
    if node.get('sub_client_invoice_required') is not None:
        return node['sub_client_invoice_required']
    if node.get('invoice_requirement_override') is not None:
        return node['invoice_requirement_override']
    if node.get('payment_method') != 'special':
        return True if mode == 'incl_tax' else False if mode == 'excl_tax' else None
    if node.get('price_aggregate'):
        required=[invoice_required(child) for child in node['children']]
        return True if True in required else None if None in required or not required else False
    return True if mode=='incl_tax' else False if mode=='excl_tax' else None


def special_root_ids(db, order_ids):
    roots = {order_id: order_id for order_id, in db.query(TranslationProject.id).filter(
        TranslationProject.id.in_(order_ids), TranslationProject.annotation_migrated_at.is_(None))}
    roots.update(db.query(TranslationSubOrder.id, TranslationSubOrder.parent_project_id)
                 .filter(TranslationSubOrder.id.in_(order_ids)).all())
    if len(roots) != len(order_ids):
        raise HTTPException(404, '订单不存在')
    return roots


def special_order(root, settings, order_id):
    if root.get('payment_method') != 'special':
        raise HTTPException(422, '该项目不属于特殊结算')
    special_settlement.apply_settings(root, settings)
    node = next((node for node in special_settlement.order_nodes(root) if node['id'] == str(order_id)), None)
    if node is None:
        raise HTTPException(404, '订单不属于该笔译项目')
    return node


def invoice_document(db, project_id):
    row = db.get(documents.TranslationProjectDocuments, project_id, populate_existing=True)
    if row is None:
        row = documents.TranslationProjectDocuments(project_id=project_id, quotation_revision=0)
        db.add(row)
    return row


def read(db,project_id,order_id=None,*,special=False,invoice_only=False):
    from translation_price_rollup import price_details
    from translation_customer_finance import read as read_finance
    data=read_finance(db,project_id,invoice_only=True) if invoice_only else read_finance(db,project_id)
    root=data['item']
    def find(node):return node if node['id']==str(order_id or project_id) else next((found for child in node.get('children',[]) if (found:=find(child))),None)
    node=find(root)
    if node is None:raise HTTPException(404,'订单不属于该笔译项目')
    doc=db.get(documents.TranslationProjectDocuments,project_id) if documents.ready(db) else None
    if special:
        settings = (doc.quotation_data or {}).get('_special_settlement', {}) if doc else {}
        node = special_order(root, settings, order_id or project_id)
        state = special_settlement.invoice_state(settings.get(node['id'], {}))
        required = node['invoice_required']
        tax_mode = node['special_tax_mode']
        from special_settlement_amounts import translation_invoice_amounts
        totals = translation_invoice_amounts(db, root.get('client_id'), project_id, node['id'])
    else:
        record=db.query(FinanceRecord).filter_by(project_id=project_id).first()
        invoice = document_invoice(doc)
        state={'invoice_status':record.invoice_status if record else 'unissued','proofs':invoice.get('proofs',''),
               'issued_by':invoice.get('issued_by'), 'issued_notification':invoice.get('issued_notification'),
               'customer_sent':invoice.get('customer_sent')}
        required, tax_mode, totals = invoice_required(node), node.get('effective_billing_tax_mode'), node.get('billing_totals',{})
    version=hashlib.sha256(json.dumps(state,sort_keys=True).encode()).hexdigest()
    return {**state,'first_billing_period':root.get('first_billing_period'),'second_billing_period':root.get('second_billing_period'),'version':version,'project_id':str(project_id),'order_id':node['id'],'order_no':node['order_no'],
            'history': [event for event in (doc.quotation_data or {}).get('_invoice_history', [])
                        if event.get('order_id') == (node['id'] if special else str(project_id))
                        and event.get('special', False) == special] if doc else [],
            'client_id':root.get('client_id'),'client_name':root.get('client_short_name') or '-','required':required,
            'sub_client_id':root.get('document_sub_client_id', root.get('sub_client_id')),
            'tax_mode':tax_mode,'totals':totals,'page_split':node.get('page_split'),
            'price_details': price_details(node),
            'note':(root.get('document_notes') or {}).get('invoice',''),'payment_version':data['payment']['version']}


def save(db,project_id,payload,actor_id,order_id=None,*,special=False,commit=True):
    import translation_finance_audit as audit
    from crud import get_translation_project
    from editor_screenshot_service import references,valid_references,ready,promote_business_references,now,api_time
    from editor_screenshot_models import EditorScreenshot
    if not special:
        audit.require_ready(db)
    from models import Client,SubClient
    from sqlalchemy import func
    client_id=db.query(func.coalesce(TranslationProject.client_id,SubClient.parent_client_id)).outerjoin(SubClient,SubClient.id==TranslationProject.sub_client_id).filter(TranslationProject.id==project_id).scalar()
    if client_id:db.query(Client.id).filter_by(id=client_id).with_for_update().first()
    project=db.query(TranslationProject).filter_by(id=project_id).with_for_update().populate_existing().first()
    if project is None:raise HTTPException(404,'笔译项目不存在')
    project=get_translation_project(db,project_id)
    current=read(db,project_id,order_id,special=special)
    if current['version']!=payload.version:raise HTTPException(409,'发票信息已更新，请重新加载后核对')
    from invoice_lifecycle_state import validate_legacy_transition
    validate_legacy_transition(current['invoice_status'],payload.invoice_status)
    refs=references(payload.proofs)
    if refs:
        if refs!=valid_references(payload.proofs):raise HTTPException(422,'发票截图引用无效')
        if not ready(db):raise HTTPException(503,'截图功能尚未初始化')
        images=db.query(EditorScreenshot).filter(EditorScreenshot.id.in_(refs)).all()
        if len(images)!=len(refs) or any(not image.blob_sha256 or image.expires_at and api_time(image.expires_at)<=now() for image in images):raise HTTPException(422,'发票截图不存在或已过期')
        promote_business_references(db,refs)
    if not documents.ready(db):raise HTTPException(503,'项目单据存储尚未初始化')
    moment=business_now()
    doc=invoice_document(db, project_id)
    actor=db.get(AppUser, actor_id)
    before_invoice = {key: current[key] for key in ('invoice_status', 'proofs')}
    after_invoice = {'invoice_status': payload.invoice_status, 'proofs': payload.proofs}
    if before_invoice != after_invoice:
        history = list((doc.quotation_data or {}).get('_invoice_history', []))
        history.append({
            'id': str(uuid4()), 'order_id': str(order_id or project_id) if special else str(project_id),
            'special': special, 'actor_id': str(actor_id), 'actor_name': actor.full_name or actor.username,
            'at': moment.isoformat(), 'before': before_invoice, 'after': after_invoice,
        })
        doc.quotation_data = {**(doc.quotation_data or {}), '_invoice_history': history}
    if special:
        state = {'invoice_status': payload.invoice_status, 'proofs': payload.proofs}
        if payload.invoice_status == 'issued':
            state['issued_by'] = current['issued_by'] or action_value(actor, moment)
        else:
            state.update(issued_by=None, issued_notification=None, invoice_sent=False, customer_sent=None)
        special_settlement.update_order_data(doc, order_id or project_id, state, actor_id, moment)
        if commit:
            db.commit()
        else:
            db.flush()
        return read(db, project_id, order_id, special=True)
    project.invoice_data = {key:current[key] for key in ('invoice_status', 'proofs')}
    project.invoice_data.update({key:current[key] for key in ('issued_by', 'issued_notification', 'customer_sent') if current[key]})
    before=audit.capture(project)
    record=db.query(FinanceRecord).filter_by(project_id=project_id).with_for_update().first()
    if record is None:
        record=FinanceRecord(id=uuid4(),project_id=project_id,created_at=moment.replace(tzinfo=None));db.add(record)
    record.invoice_status=payload.invoice_status;record.edited_by=actor_id;record.updated_at=moment.replace(tzinfo=None)
    state = {**document_invoice(doc), 'invoice_status':payload.invoice_status, 'proofs':payload.proofs}
    if payload.invoice_status == 'issued' and (current['invoice_status'] != 'issued' or not current['issued_by']):
        state['issued_by'] = action_value(actor, moment)
    elif payload.invoice_status != 'issued':
        state.pop('issued_by', None)
        state.pop('issued_notification', None)
    update_document_invoice(doc, state, actor_id, moment)
    project.invoice_data=state
    db.flush();audit.append(db,actor,project,before)
    from invoice_settlement_units import record_project_invoice_write
    record_project_invoice_write(db,actor,'translation',project_id,project.client_id,current,
                                {'invoice_status':payload.invoice_status,'proofs':payload.proofs})
    if commit:
        db.commit()
    return {**read(db,project_id,order_id),'previous_payment_version':current['payment_version']}


def record_completion_notice(db, project_id, actor, moment, *, order_id=None, special=False):
    if special:
        doc = invoice_document(db, project_id)
        special_settlement.update_order_data(doc, order_id or project_id,
            {'issued_notification': action_value(actor, moment)}, actor.id, moment)
        return
    doc = db.get(documents.TranslationProjectDocuments, project_id)
    invoice = document_invoice(doc)
    action = action_value(actor, moment)
    update_document_invoice(doc, {**invoice, 'issued_by':invoice.get('issued_by') or action,
                                  'issued_notification':action}, actor.id, moment)


def set_customer_sent(db, project_id, actor, sent, *, order_id=None, special=False):
    if not documents.ready(db):
        raise HTTPException(503, '项目单据存储尚未初始化')
    if not db.query(TranslationProject.id).filter_by(id=project_id).with_for_update().first():
        raise HTTPException(404, '笔译项目不存在')
    if special:
        invoice = read(db, project_id, order_id, special=True)
        if bool(invoice['customer_sent']) == sent:
            return {'customer_sent': invoice['customer_sent']}
        if sent and status_base(invoice['invoice_status']) not in ('issued','reissued_void','reissued_red'):
            raise HTTPException(422, '请先确认已开票')
        moment = business_now()
        action = action_value(actor, moment) if sent else None
        special_settlement.update_order_data(invoice_document(db, project_id), order_id or project_id,
            {'invoice_sent': sent, 'customer_sent': action}, actor.id, moment)
        db.commit()
        return {'customer_sent': action}
    doc = db.get(documents.TranslationProjectDocuments, project_id)
    invoice = document_invoice(doc)
    if bool(invoice.get('customer_sent')) == sent:
        return {'customer_sent': invoice.get('customer_sent')}
    if sent:
        record = db.query(FinanceRecord).filter_by(project_id=project_id).first()
        if not record or status_base(record.invoice_status) not in ('issued','reissued_void','reissued_red'):
            raise HTTPException(422, '请先确认已开票')
    moment = business_now()
    action = action_value(actor, moment) if sent else None
    if doc is None:
        doc = documents.TranslationProjectDocuments(project_id=project_id, quotation_revision=0)
        db.add(doc)
    update_document_invoice(doc, {**invoice, 'customer_sent':action}, actor.id, moment)
    db.commit()
    return {'customer_sent': action}


def attach(db,result,*,details=None):
    ids=[UUID(item['id']) for item in result.get('items',[])]
    states={str(project_id):status for project_id,status in db.query(FinanceRecord.project_id,FinanceRecord.invoice_status).filter(FinanceRecord.project_id.in_(ids))} if ids else {}
    doc_model = documents.TranslationProjectDocuments
    if details is None:
        details = ({str(doc.project_id): document_invoice(doc) for doc in db.query(doc_model).filter(doc_model.project_id.in_(ids))}
                   if ids and documents.ready(db) else {})
    for item in result.get('items',[]):
        pending=[item]
        while pending:
            node=pending.pop();node['invoice_status']=states.get(item['id'],'unissued');node['invoice_required']=invoice_required(node)
            invoice = details.get(item['id'], {})
            for field in ('issued_by', 'issued_notification', 'customer_sent'):
                node[field] = invoice.get(field)
            pending.extend(node.get('children',[]))
    return result
