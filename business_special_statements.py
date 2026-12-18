"""口译等业务特殊结算单内编辑及单据发票；复用工作区 JSON 和审计。"""
from copy import deepcopy
from decimal import Decimal,InvalidOperation
from uuid import UUID
from fastapi import HTTPException
from annotation_progress_time import business_now
from invoice_parties import SUBJECTS


def edit_document(db,board,data):
    import customer_statements as statements
    from statement_collection_accounts import snapshot
    from statement_row_presentation import validate_date_change
    fields=data.get('fields',{});rows=data.get('rows',[])
    if not isinstance(fields,dict) or not isinstance(rows,list) or len(rows)>5000:raise HTTPException(422,'单据修改内容无效')
    text_fields={'name','company','title','client_name','client_code','issue_date','billing_label','bank_name','account_name','account_number'}
    for key,value in fields.items():
        if key=='collection_account_choice':
            board['statement'].update(collection_account_choice=value,personal_collection_account=snapshot(db,value,allow_company=True))
        elif key=='stamp_image':
            statements.require_private_statement_settings()
            board['statement'][key]=statements.clean_stamp(value)
        elif key=='tax_included':
            if not isinstance(value,bool):raise HTTPException(422,'含税设置无效')
            board['statement'][key]=value
        elif key in text_fields:
            if not isinstance(value,str) or len(value)>500:raise HTTPException(422,'单据文字内容无效')
            if key in statements.PAYMENT_ACCOUNT_FIELDS:
                statements.require_private_statement_settings();board['statement'].setdefault('settings',{})[key]=value
            elif key=='name':
                if not value.strip():raise HTTPException(422,'请填写对账单名称')
                board['name']=value.strip()
            else:board['statement'][key]=value
        else:raise HTTPException(422,'单据字段无效')
    members={row['line_id']:row for row in board['statement']['rows']};seen=set()
    numbers={'quantity','unit_price','unit_size','subtotal'}
    texts={'received_date','received_date_reason','project_name','language_pair','basis','unit_label','currency','remarks','billing_month'}
    for item in rows:
        uid=item.get('row_id');changes=item.get('fields')
        if uid not in members or uid in seen or not isinstance(changes,dict):raise HTTPException(422,'项目行不存在或重复')
        seen.add(uid);row=members[uid];validate_date_change(row,changes,board['statement'].get('module'))
        for key,value in changes.items():
            if key in numbers:
                if value in (None,''):row[key]=None;continue
                try:amount=Decimal(str(value))
                except (InvalidOperation,ValueError):raise HTTPException(422,'请填写有效的数量或金额')
                if not amount.is_finite() or abs(amount)>Decimal('999999999999') or key=='unit_size' and amount<=0:raise HTTPException(422,'数量或金额超出范围')
                row[key]=format(amount,'f')
            elif key in texts:
                if not isinstance(value,str) or len(value)>5000:raise HTTPException(422,'项目文字内容无效')
                row[key]=value
            else:raise HTTPException(422,'项目字段无效')


def save_invoice(db,board,data,user):
    from statement_special_documents import validate_invoice_proofs
    if board.get('mode')!='special' or board['status']!='active':raise HTTPException(422,'请选择有效特殊结算对账单')
    status=data.get('status','unissued');proofs=data.get('proofs','');subject=data.get('subject_key')
    if status not in ('unissued','partial','issued') or not isinstance(proofs,str) or len(proofs)>20000 or subject not in (*SUBJECTS,None):raise HTTPException(422,'发票资料无效')
    if data.get('invoice_required') is not None and not isinstance(data['invoice_required'],bool):raise HTTPException(422,'开票需求无效')
    if data.get('invoice_required',board.get('invoice_required')) is False and status!='unissued':raise HTTPException(422,'无需发票的单据不能登记已开票')
    validate_invoice_proofs(db,proofs)
    if 'invoice_required' in data:board['invoice_required']=data['invoice_required']
    from invoice_special_units import write_board_invoice
    write_board_invoice(db,board,data,user)


def documents(db,user,*,client_id=None,months=None,manager_ids=None,only_mine=False,client_manager=None,manager_basis='customer',excluded_customers=''):
    import interpretation_customer_finance as finance
    import business_finance_source as sources
    from client_primary_managers import financial_query
    from interpretation_statement_workspace import rendered
    from statement_materials import redact_business
    from invoice_special_units import invoice_project_scope
    from models import SubClient
    Model=sources.model()
    query=financial_query(db,db.query(Model),Model,user,manager_ids,only_mine,client_manager,manager_basis=manager_basis,excluded_customers=excluded_customers)
    allowed,clients=invoice_project_scope(query.outerjoin(SubClient,Model.sub_client_id==SubClient.id),Model,client_id)
    if not clients:
        return []
    # 三类项目共用同一工作区。只传输当前类型的有效特殊单和修订号。
    storage=finance.InterpretationCustomerFinance
    ws=storage.payload['_oral_workspace']
    boards=ws['boards']
    prefix=sources.MODULE.get()+':special:'
    if db.get_bind().dialect.name=='postgresql':
        from sqlalchemy import cast,func
        from sqlalchemy.dialects.postgresql import JSONB
        boards=func.jsonb_path_query_array(cast(boards,JSONB),
            '$[*] ? (@.mode == "special" && @.status == "active" && @.group starts with $prefix)',
            cast({'prefix':prefix},JSONB))
    rows=db.query(storage.client_id,ws['revision'].as_integer(),boards).filter(storage.client_id.in_(clients))
    result=[]
    for owner,revision,items in rows:
        for board in items or []:
            if not board.get('group','').startswith(prefix) or board.get('mode')!='special' or board.get('status')!='active':continue
            if months and not set(months)&set(board['months']):continue
            ids=list(dict.fromkeys(row['root_id'] for row in board['statement']['rows']))
            anchors=[uid for uid in ids if uid in allowed]
            if not anchors:continue
            required=board.get('invoice_required')
            if required is None:
                values=[(sources.record(db,UUID(uid)).payload if sources.record(db,UUID(uid)) else {}).get('settlement',{}).get('invoice_required') for uid in ids]
                required=True if True in values else None if None in values else False
            paper=redact_business(rendered(board)['statement'])
            result.append(dict(client_id=str(owner),project_id=anchors[0],board_id=board['id'],revision=revision,name=board['name'],statement=paper,project_ids=ids,totals=paper['totals'],subject_key=paper.get('subject_key'),invoice_required=required,invoice=deepcopy(board.get('invoice',{}))))
    return result


def invoice_items(db,user,refs):
    available={item['board_id']:item for item in documents(db,user)};seen=set();items=[]
    for ref in refs:
        uid=str(ref.board_id)
        if uid in seen:raise HTTPException(422,'对账单不能重复选择')
        seen.add(uid);doc=available.get(uid)
        if not doc or doc['invoice_required'] is not True:raise HTTPException(422,'请选择有效且需开票的特殊结算对账单')
        if doc['revision']!=ref.revision:raise HTTPException(409,'特殊结算对账单已变化，请重新加载')
        items.append(dict(id=uid,board_id=uid,anchor_id=doc['project_id'],project_ids=doc['project_ids'],client_id=doc['client_id'],sub_client_id=None,revision=doc['revision'],required=True,order_no=doc['statement'].get('statement_number') or doc['name'],project_name=doc['name'],totals=doc['totals'],subject_key=doc['subject_key'],invoice_type='electronic_normal',month='、'.join(doc['statement'].get('months',[])),client_name=doc['statement'].get('client_name','')))
    return items


def register_request_invoice(db,user,request,board_id,data):
    import interpretation_statement_workspace as workspace
    item=next(item for item in request['snapshot']['projects'] if item['id']==str(board_id))
    project,client,storage,payload,ws,group,mode=workspace.context(db,UUID(item['anchor_id']),'special',True)
    board=next((board for board in ws['boards'] if board['id']==str(board_id) and board['group']==group and board['status']=='active'),None)
    if not board:raise HTTPException(409,'对应特殊结算单已废除，请先核对单据')
    current=workspace.rendered(board)['statement']['totals']
    if current!=item['totals']:raise HTTPException(409,'特殊结算单金额已变化，请重新核对开票需求')
    before=deepcopy(ws)
    save_invoice(db,board,dict(status=data.invoice_status,proofs=data.proofs,subject_key=item.get('issuer',{}).get('subject_key') or request['submission']['subject_key']),user)
    workspace.store(db,user,client,storage,payload,ws,group,'set_special_invoice',before,commit=False)
    return storage
