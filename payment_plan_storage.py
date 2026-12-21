"""付款计划的局部保存及结算单元金额校验，不从计划生成实收记录。"""
from decimal import Decimal
from hashlib import sha256
import json
from uuid import UUID

from fastapi import HTTPException

from settlement_payment_plan import plan_dict


def only_plan(confirmation):
    """客户端只发计划时，不能将其余字段的模型默认值解释成清空实收。"""
    return (confirmation is not None and 'payment_plan' in confirmation.model_fields_set
            and confirmation.model_fields_set <= {'payment_plan', 'revision', 'payment_plan_version'})


def requested_plan(confirmation, previous):
    if 'payment_plan' not in confirmation.model_fields_set:
        return previous.get('payment_plan')
    value = confirmation.payment_plan
    plan = plan_dict(value)
    if plan and previous.get('payment_plan') and plan == plan_dict(previous['payment_plan']):
        return previous['payment_plan']
    if value and any('timing' not in item.model_fields_set for item in value.items):
        raise HTTPException(422, '请为每笔计划选择付款时间、付款区间或待定')
    return plan


def check_total(plan, previous, totals):
    """已存的旧计划可以随原单据保留，调整计划时须按最新应收重新调平。"""
    if plan is None or plan == previous.get('payment_plan'):
        return
    amount = totals.get(plan['currency'])
    if len(totals) != 1 or amount is None or Decimal(str(amount)) != Decimal(plan['total']):
        raise HTTPException(422, '付款计划币种和合计必须与当前结算单元应收总额一致，请重新核对')


def _statement_scope(db, project):
    """与笔译进账台账共用有效单据口径。None 表示未出单，空字典表示不能确定应收。"""
    from translation_statement_status import attach
    from customer_statement_workspace import StatementWorkspace, display_data

    attach(db, [project])
    papers = []
    for link in project.statement_status:
        workspace = db.get(StatementWorkspace, UUID(link['client_id']))
        if not workspace:
            continue
        board = next((b for b in workspace.payload['boards'] if b['id'] == link['board_id']), None)
        if not board or board.get('status') == 'void' or board.get('settlement_scope') == 'special':
            continue
        paper = display_data(workspace.payload, board, group_directions=False, include_private=False)
        if any(line['root_id'] == str(project.id) for line in paper['rows']):
            papers.append(paper)
    if not papers:
        return None, set()
    if len(papers) != 1 or papers[0]['pending']:
        return {}, {project.id}
    return papers[0]['totals'], {UUID(str(line['root_id'])) for line in papers[0]['rows']}


def translation_scope(db, project, *, lock=False):
    """同一张有效单优先，其次同结算组。仅共享约定计划，各母单实收保持独立。"""
    from translation_customer_finance import (attach_monthly_payment_peers, monthly_tax_projects,
                                              statement_client_id)
    from translation_document_requirements import attach as attach_documents
    from translation_payment_confirmation import TranslationPaymentConfirmation as Confirmation, ready, record_value
    from translation_statement_status import attach as attach_status

    if not statement_client_id(project):
        return None, [], {}
    statement, ids = _statement_scope(db, project)
    if not ids:
        attach_documents(db, [project])
        attach_monthly_payment_peers(db, [project])
        peers = monthly_tax_projects(db, project)
        attach_status(db, peers)
        ids = {project.id, *(p.id for p in peers if not p.statement_status)}
    if len(ids) < 2 or not ready(db):
        return statement, [], {}
    if lock:
        # 另一个入口可能先锁住本组其他项目。立即报冲突，避免相互等待或创建两份计划。
        from models import TranslationProject
        from sqlalchemy.exc import OperationalError
        try:
            db.query(TranslationProject.id).filter(TranslationProject.id.in_(ids)).order_by(
                TranslationProject.id).with_for_update(nowait=True).all()
        except OperationalError as exc:
            if getattr(exc.orig, 'pgcode', None) == '55P03' or getattr(exc.orig, 'sqlstate', None) == '55P03':
                raise HTTPException(409,'同一结算单元正在修改，请重新打开后保存') from exc
            raise
    rows = db.query(Confirmation).filter(Confirmation.project_id.in_(ids)).order_by(
        Confirmation.project_id).populate_existing().all()
    owners = [row for row in rows if record_value(row).get('payment_plan')]
    plan = record_value(owners[0])['payment_plan'] if owners else None
    snapshot = [sorted(map(str,ids)), [(str(row.project_id),row.revision) for row in owners]]
    version = sha256(json.dumps(snapshot).encode()).hexdigest()
    return statement, owners, {'payment_plan':plan,'payment_plan_version':version}


def translation_totals(db, project):
    from translation_customer_finance import read, payment_summary
    from translation_document_requirements import GROUPED_SETTLEMENT_MODES

    db.flush()
    root = read(db, project.id)['item']
    if root['payment_method'] == 'special':
        raise HTTPException(422, '特殊结算请在对应结算单元按实际结算金额设置付款计划')
    statement = root['payment_plan_statement_totals']
    if statement is not None:
        return statement
    if root['payment_method'] in GROUPED_SETTLEMENT_MODES and root['client_id'] and root['billing_month']:
        summary = payment_summary(db, project, root['payment_method'])
        if summary['order_count'] > 1:
            return {} if summary['pending'] else summary['billing_totals']
    return root['billing_totals']


def unbilled_plan(records, module, roots):
    """未出单合并计划只能带入同模块、完整覆盖同组母订单的结算单元。"""
    ids = set(map(str, roots))
    plans = [row['plan'] for row in (records or {}).values()
             if row['module'] == module and set(row['roots']) == ids]
    return plans[0] if len(plans) == 1 else None


def individual_statement_totals(db, module, uid, client_id):
    """口译、标注、招聘的逐笔单独结算按有效单据的实际合计制订计划。"""
    if not client_id:
        return None
    from interpretation_customer_finance import InterpretationCustomerFinance as Finance
    from interpretation_statement_workspace import rendered
    boards = db.query(Finance.payload['_oral_workspace']['boards']).filter(
        Finance.client_id == UUID(str(client_id))).scalar()
    active = [board for board in boards or [] if board.get('status') == 'active'
              and board.get('mode') == 'individual' and board.get('group', '').startswith(module+':')
              and any(line['root_id'] == str(uid) for line in board['statement']['rows'])]
    if not active:
        return None
    if len(active) != 1:
        return {}
    paper = rendered(active[0])['statement']
    return {} if paper['pending'] else paper['totals']
