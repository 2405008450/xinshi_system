"""全职外派客户结算。月份由生成子单时的不可变编号决定。"""
from collections import defaultdict
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import event, func
from sqlalchemy.orm import Session

from pricing_scope_metadata import read_many, write

KIND = 'dispatch_settlement'
PREFIX = 'dispatch-month:'


def parent_id(project):
    key = project.idempotency_key or ''
    return UUID(key.split(':')[1]) if key.startswith(PREFIX) else project.id


@event.listens_for(Session, 'after_flush')
@event.listens_for(Session, 'after_soft_rollback')
def invalidate(db, *_):
    db.info.pop(KIND, None)


def preload(db, projects):
    from recruitment_models import RecruitmentProject as Project
    from interpretation_customer_finance import InterpretationCustomerFinance as Finance
    from business_reference_prices import client_id

    cache = db.info.setdefault(KIND, {})
    parents = {parent_id(p): client_id(p) for p in projects if p.project_subtype == '全职外派' and p.id not in cache}
    if not parents:
        return
    settings = read_many(db, KIND, parents)
    sequences = read_many(db, 'dispatch_order', parents)
    children = defaultdict(list)
    query = db.query(Project).filter(Project.idempotency_key.startswith(PREFIX),
        func.substr(Project.idempotency_key, len(PREFIX)+1, 36).in_([str(uid) for uid in parents]))
    for p in query.order_by(Project.idempotency_key):
        uid = parent_id(p)
        if client_id(p) == parents[uid] and p.project_subtype == '全职外派':
            children[uid].append(dict(id=str(p.id), month=p.idempotency_key.split(':')[-1],
                                      order_no=p.order_no, project_name=p.project_name))
    issued = {}
    clients = set(parents.values()) - {None}
    boards = Finance.payload['_oral_workspace']['boards']
    for cid, values in db.query(Finance.client_id, boards).filter(Finance.client_id.in_(clients)):
        for board in values or []:
            if board['status'] == 'active' and board['group'].startswith('recruitment:'):
                for line in board['statement']['rows']:
                    issued[cid, line['root_id']] = board
    for uid, cid in parents.items():
        config = settings[uid]
        months = config.get('months', 3)
        units, pending, frozen = [], [], {}
        rank = {key: n for n, key in enumerate(sequences[uid].get('ids', []))}
        children[uid].sort(key=lambda item: rank.get(item['id'], len(rank)))
        position = {item['id']: n for n, item in enumerate(children[uid])}
        for item in children[uid]:
            board = issued.get((cid, item['id']))
            if board:
                if board['id'] not in frozen:
                    unit = dict(key=board['group'], items=[], issued=True, months=board.get('dispatch_months', months))
                    frozen[board['id']] = unit
                    units.append(unit)
                frozen[board['id']]['items'].append(item)
            else:
                pending.append(item)
        for start in range(0, len(pending), months):
            items = pending[start:start+months]
            units.append(dict(key=f"recruitment:individual:dispatch:{uid}:{items[0]['id']}",
                              items=items, issued=False, months=months))
        units.sort(key=lambda u: position[u['items'][0]['id']])
        locked = bool(frozen) or (cid, str(uid)) in issued
        base = dict(locked=locked, parent_id=str(uid), months=months, revision=config.get('revision', 0))
        cache[uid] = dict(**base, is_parent=True, units=units)
        for index, unit in enumerate(units, 1):
            unit['number'] = index
            for item in unit['items']:
                cache[UUID(item['id'])] = dict(**base, is_parent=False, units=[unit], month=item['month'])


def cycle(db, project):
    if getattr(project, 'project_subtype', None) != '全职外派':
        return None
    if project.id not in db.info.get(KIND, {}):
        preload(db, [project])
    return db.info[KIND].get(project.id)


def current(value):
    if value and value['units']:
        return next((u for u in value['units'] if not u['issued']), value['units'][-1])


def save(db, project, months, revision):
    from recruitment_models import RecruitmentProject
    if project.project_subtype != '全职外派':
        raise HTTPException(422, '仅全职外派可以设置付款周期')
    uid = parent_id(project)
    parent = db.query(RecruitmentProject).filter_by(id=uid).with_for_update().one_or_none()
    if not parent or parent.project_subtype != '全职外派':
        raise HTTPException(422, '未找到全职外派母订单')
    db.info.get('pricing_scope_metadata_reads', {}).pop((KIND, uid), None)
    config = read_many(db, KIND, [uid])[uid]
    if revision != config.get('revision', 0):
        raise HTTPException(409, '付款周期已更新，请刷新后重试')
    if months != config.get('months', 3):
        invalidate(db)
        if cycle(db, parent)['locked']:
            raise HTTPException(409, '已有对账单，请先在对账窗口处理原单，再修改付款周期')
        write(db, KIND, uid, dict(months=months, revision=revision+1))
        db.flush()


def summarize(db, rows):
    from decimal import Decimal
    import business_finance as business
    from finance_settlement_ledger import money_sum
    from interpretation_board_payments import ledger_units
    from recruitment_models import RecruitmentProject

    parents = [row for row in rows if row.get('dispatch_cycle', {}).get('is_parent')]
    if not parents:
        return
    children = {row['id']: row for row in rows if row.get('dispatch_cycle') and not row['dispatch_cycle']['is_parent']}
    missing = {UUID(i['id']) for row in parents for unit in row['dispatch_cycle']['units']
               for i in unit['items'] if i['id'] not in children}
    if missing:
        projects = business.source.project_query(db, 'recruitment').filter(RecruitmentProject.id.in_(missing)).all()
        saved = business.records(db, 'recruitment', projects)
        for project in projects:
            children[str(project.id)] = business.context(db, 'recruitment', project, stored=saved[project.id])
    boards, covered = ledger_units(db, list(children.values()), 'recruitment', include_individual=True)
    for row in parents:
        ids = {i['id'] for unit in row['dispatch_cycle']['units'] for i in unit['items']}
        sources = [children[k] for k in ids.difference(covered) if k in children]
        sources.extend(board for board in boards if ids.intersection(board['project_ids']))
        total = money_sum(s['billing_totals'] for s in sources)
        paid = money_sum(s['received_totals'] for s in sources)
        balance = {c: format(Decimal(total.get(c, '0')) - Decimal(paid.get(c, '0')), '.2f')
                   for c in total.keys() | paid.keys()}
        complete = bool(total) and all(Decimal(v)<=0 for v in balance.values())
        status = 'full' if complete else 'partial' if any(Decimal(v)>0 for v in paid.values()) else 'unpaid'
        row.update(payment_status=status, billing_totals=total, received_totals=paid,
                   payment_difference={c: format(-Decimal(v), '.2f') for c, v in balance.items()},
                   dispatch_summary=dict(total=total, paid=paid, unpaid=balance))
