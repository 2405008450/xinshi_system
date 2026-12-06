"""从既有财务审计生成结算模式变更提示，不改历史单据及项目金额。"""
from datetime import datetime
from types import SimpleNamespace
from uuid import UUID
from copy import deepcopy
from sqlalchemy import inspect,func
from annotation_progress_time import business_datetime

LABELS={'individual':'逐笔独立结算','sub_client':'子客户合并结算','monthly':'多单合并结算','statement':'多单合并结算','special':'特殊结算'}


def active_boards(db,project):
    from customer_statement_workspace import StatementWorkspace
    from translation_statement_number import numbers
    from statement_document_status import normalize
    if not inspect(db.connection()).has_table(StatementWorkspace.__tablename__):return []
    client_id=project.client_id or (project.sub_client.parent_client_id if project.sub_client else None)
    row=db.get(StatementWorkspace,client_id) if client_id else None
    if not row:return []
    payload=deepcopy(row.payload);normalize(payload)
    linked={task.get('board_id') for task in payload.get('tasks',{}).values() if any(str(line.get('root_id'))==str(project.id) for line in task.get('rows',[]))}
    codes=numbers(db,client_id)
    return [dict(board_id=board['id'],name=board['name'],number=codes.get(board['id']) or '',months=board.get('billing_months',[])) for board in payload.get('boards',[]) if board['id'] in linked and board.get('status')!='void']


def board_notices(db,board,lines):
    if db is None:return []
    from translation_finance_audit import TranslationFinanceEvent as Event,TranslationFinanceEventItem as Item
    if 'settlement_mode_notice_ready' not in db.info:
        check=inspect(db.connection());db.info['settlement_mode_notice_ready']=check.has_table(Event.__tablename__) and check.has_table(Item.__tablename__)
    if not db.info['settlement_mode_notice_ready']:return []
    roots=tuple(sorted({str(line.get('root_id')) for line in lines if line.get('root_id')}))
    if not roots:return []
    try:ids=[UUID(value) for value in roots]
    except ValueError:return []
    cache=db.info.setdefault('settlement_mode_notice_events',{})
    if roots not in cache:
        before=Item.before_snapshot['payment_method'].as_string();after=Item.after_snapshot['payment_method'].as_string()
        cache[roots]=db.query(Event.project_id,Item.order_no,Event.actor_name,Event.created_at,before,after).join(Item,Item.event_id==Event.id).filter(Event.project_id.in_(ids),before.is_not(None),after.is_not(None),before!=after).order_by(Event.created_at.desc()).all()
    events=cache[roots]
    if not events:return []
    generated=board.get('generated_at')
    if not generated:
        from models import TranslationProject,SubClient
        from customer_statement_workspace import board_generated_times
        clients=db.query(func.coalesce(TranslationProject.client_id,SubClient.parent_client_id)).outerjoin(SubClient,SubClient.id==TranslationProject.sub_client_id).filter(TranslationProject.id.in_(ids)).distinct().all()
        dates=db.info.setdefault('settlement_mode_notice_dates',{})
        for (client_id,) in clients:
            key=(str(client_id),board['id'])
            if key not in dates:dates[key]=board_generated_times(db,SimpleNamespace(client_id=client_id,payload={'boards':[board]})).get(board['id'])
            if dates[key]:generated=dates[key];break
    cutoff=business_datetime(datetime.fromisoformat(generated.replace('Z','+00:00'))) if isinstance(generated,str) else business_datetime(generated) if generated else None
    seen=set();result=[]
    for project_id,order_no,actor,created_at,before,after in events:
        before='monthly' if before=='statement' else before;after='monthly' if after=='statement' else after
        if before==after or project_id in seen:continue
        when=business_datetime(created_at)
        if cutoff and when<=cutoff:continue
        seen.add(project_id)
        result.append(dict(order_no=order_no,before=before,after=after,actor_name=actor,changed_at=when.isoformat(),message=f'{order_no} 的结算模式已由“{LABELS.get(before,before)}”改为“{LABELS.get(after,after)}”；本对账单未相应调整，需要重新生成对账单。'))
    return result


def decorate_documents(db,documents):
    result=deepcopy(documents)
    for board in result:
        statement=board.get('statement')
        if isinstance(statement,dict):statement['settlement_mode_notices']=board_notices(db,board,statement.get('rows',[]))
    return result
