"""按截图、客户经理合并进账待核通知。分派与流水同事务保存。"""
from department_utils import ADMIN_DEPARTMENT_NAMES
import logging
from collections import defaultdict
from typing import Literal
from uuid import UUID, uuid5, NAMESPACE_URL

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import incoming_payments as payments
from chat_time import now
from client_primary_managers import responsibility_states
from database import get_db
from finance_payment_screenshots import ACCOUNTS, Receipt, Review, _summary_status, read, write
from hr_access import can_manage_hr
from icbc_matching import ROUND_REVIEW, round_registration_clients
from models import AppNotification, AppUser
from notification_ws import broadcast_to_users, dispatch_personal_message
from organization_service import department_condition
from schemas import NotificationResponse

router = APIRouter(prefix='/incoming-assignments', tags=['进账核对通知'])
BANKS = {k: v for group in ACCOUNTS.values() for k, v in group.items()}
SUPERVISORS = frozenset({'williamzhao', 'lulu', 'ethan'})


def managers(db):
    return db.query(AppUser).filter(AppUser.is_active.is_(True), AppUser.is_deleted.is_(False),
                                    department_condition(db, ['客户部', '销售部', '销售']))


def can_receive(db, user):
    return supervisor(user) or can_manage_hr(db,user) or managers(db).filter(AppUser.id == user.id).first() is not None


def supervisor(user):
    return (user.username or '').casefold() in SUPERVISORS and user.is_active and not user.is_deleted


def review_kind(row):
    from icbc_matching import PERSONAL, PENDING
    status = _summary_status(row)
    if status not in ('需人工核对', PENDING):
        return status
    reason = row.get('reason') or ''
    if row.get('recheck_conflict'):
        return '再次提取结果冲突'
    if row.get('payer_review'):
        return '户名识别不一致'
    if row.get('name_review'):
        return '户名候选待核实'
    if row.get('short_name_review'):
        return '客户简称匹配'
    if row.get('sub_client_review'):
        return '二级子客户'
    if row.get('wechat_near'):
        return '近似匹配'
    if row.get('progress_review') or reason == payments.PROGRESS_REVIEW:
        return '已有进度款'
    if any(s in reason for s in ('同金额有多个结算单元','结算单元有 ','同金额命中多个','个同额结算单元')):
        return '同金额多个结算单元'
    if row.get('target'):
        return '已匹配但存在疑点'
    if row.get('possible_income') or row.get('unverified_amount') or row.get('amount_review'):
        return '收入或金额存疑'
    if reason == ROUND_REVIEW:
        return '整百金额'
    if row.get('account') in PERSONAL:
        return '个人账户未匹配'
    if row.get('similar'):
        return '近似匹配'
    return '收入或金额存疑'


def kind(row):
    if (_summary_status(row) == '未匹配客户' and
            (row.get('amount_candidates') or (row.get('delivery') or {}).get('status') == '仅金额匹配')):
        return '仅金额匹配'
    return review_kind(row)


REFUND_STATUS = '系统已成功核对（可能需退定金）'
REFUND_HINT = '请核实是否需要退回定金'


def masked_payer(row):
    return '*' in payments.clean(row.get('payer'))


def manual_client(row):
    return (row.get('designated_client') if row.get('designated_token') == identity(row) else None) or row.get('bound_client')


def refund_review(row):
    return (_summary_status(row)==REFUND_STATUS and not row.get('reviewer')
            and '人工核对' not in (row.get('resolution') or ''))


def pending(row):
    from icbc_matching import PENDING
    return (not any(row.get(k) for k in ('duplicate_of','duplicate_payment','archived_override',
                                         'recheck_conflict','excluded','legacy_project'))
            and (_summary_status(row) in ('需人工核对', PENDING, '未匹配结算单元', '客户无项目','未匹配客户')
                 or kind(row) == '仅金额匹配'
                 or (refund_review(row) and not (row.get('delivery') or {}).get('final'))))


def identity(row):
    if row.get('fingerprint'):
        return row['fingerprint']
    return str(uuid5(NAMESPACE_URL, repr(tuple(row.get(k) for k in
        ('image','line','payer','at','amount','possible_income','processed_at','edited_at','reason')))))


def route_key(row):
    return row['image'], row['line'], identity(row)


def display_rows(db, **options):
    from finance_payment_screenshots import _legacy_remarks
    rows = [dict(r) for r in payments.incoming_display_rows(db, **options)]
    _legacy_remarks(db,[r for r in rows if not r.get('fingerprint') and not r.get('recognition_issue')
                       and r.get('reason') in ('请核实收支列及金额','请核对表头、交易时间、币种及收入金额',
                                               '请核实平安手机流水的账号、币种和收入金额')])
    return rows


def prepare_amounts(db, rows, user):
    if user is not None:
        cache = {}
        for row in rows:
            if (row.get('reason') != ROUND_REVIEW or not pending(row) or not row.get('fingerprint')
                    or not row.get('at') or not row.get('amount') or (row.get('delivery') or {}).get('client')):
                continue
            if 'clients' not in cache:
                cache['clients'] = payments.client_directory(db)
            name = row.get('match_name') or row.get('payer') or ''
            if '*' not in name and not payments.payer_ids(cache['clients'], name):
                row['registration_clients'] = round_registration_clients(db,user,row,payments.records(db),cache)
    unresolved = [r for r in rows if r.get('fingerprint') and r.get('at') and r.get('amount')
                  and _summary_status(r)=='未匹配客户' and not r.get('archived_override')
                  and not r.get('duplicate_of') and not r.get('recheck_conflict') and not r.get('payer_review')]
    if not unresolved or user is None:
        return
    directory = payments.client_directory(db)
    unresolved = [r for r in unresolved if payments._amount_lookup_allowed(r,directory)]
    if not unresolved:
        return
    index = payments._amount_index(payments.candidates(db,user,summary=True), payments.records(db))
    for row in unresolved:
        row['amount_candidates'] = sorted({str(o['client']) for o in payments._amount_hits(row,index)})


ZHAO_ONLY = ('未找到客户','户名识别不一致')
DISCUSS = ('客户全称重名','客户前缀重名','截断户名仅部分匹配')


def special_route(row, directory, name, ids):
    if row.get('payer_review'):
        return ZHAO_ONLY[1]
    if _summary_status(row)!='未匹配客户' or manual_client(row) or not name:
        return
    key=payments.client_key(name)
    if len(ids)>1:
        return DISCUSS[0] if key in directory and not key.endswith('...') else DISCUSS[1]
    if ids:
        return '已找到客户，待再次核对'
    if row.get('suggestions') and (key.endswith('...') or not payments.payer_prefix(key)):
        return DISCUSS[2]
    if kind(row)!='仅金额匹配' and not row.get('similar'):
        return ZHAO_ONLY[0]


def recipients(db, rows, *, directory=None):
    if not rows:
        return {}
    if directory is None:
        directory = payments.client_directory(db)
    owners = {}
    participants = {}
    owner_rows = {}
    special = {}
    ambiguous_clients = {}
    for row in rows:
        row.pop('dispatch_reason',None)
        row.pop('manager_reason', None)
        row.pop('assigned_client', None)
        delivery = row.get('delivery') or {}
        if delivery.get('fingerprint')==identity(row):
            invited=[*delivery.get('thread_owners',[]),*delivery.get('auto_owners',[])]
            if invited:
                participants[route_key(row)] = invited
        if masked_payer(row) and not manual_client(row) and not row.get('payer_review'):
            row['manager_reason']='星号户名，不自动指定主负责人'
            continue
        if row.get('name_review') and not manual_client(row):
            row['manager_reason']='户名仅供人工核对，未自动分派'
            continue
        name = row.get('match_name') or row.get('payer') or ''
        ids = [row['bound_client']] if row.get('bound_client') else (payments.short_name_ids(directory, name) or payments.payer_ids(directory, name))
        route=special_route(row,directory,name,ids)
        if route:
            key=route_key(row)
            row['dispatch_reason']=route
            if route in ZHAO_ONLY or route in DISCUSS:
                special[key]=route
                if route in DISCUSS[:2]:
                    owner_rows[key]=row
                    ambiguous_clients[key]=[(UUID(str(payments.client_root(directory,i))),UUID(str(i))) for i in ids]
                row['manager_reason']=route
                continue
        uid = ids[0] if len(ids)==1 else None
        ambiguous = len(ids)>1
        target = row.get('target') or {}
        # 代付户名可能属于其他客户。关联登记按项目归属通知，保留已确定的子客户。
        if masked_payer(row):
            uid = manual_client(row)
        elif (row.get('registered_link') or refund_review(row)) and target.get('client'):
            if not uid or not payments.unit_matches_client(directory, uid, target):
                uid = target['client']
        elif not uid and not ids:
            uid = target.get('client')
        if not uid and delivery.get('fingerprint') == identity(row):
            uid = delivery.get('client')
        if not uid and row.get('designated_token') == identity(row):
            uid = row.get('designated_client')
        if not uid and not ids:
            candidates = set(row.get('amount_candidates') or row.get('registration_clients') or [])
            if row.get('similar'):
                candidates.update(str(i) for hit in row['similar'] for i in payments.payer_ids(directory, hit['name']))
            if len(candidates)==1:
                uid = next(iter(candidates))
            ambiguous = len(candidates)>1
        if uid and str(uid) in getattr(directory, 'full_names', {}):
            uid = UUID(str(uid))
            row['assigned_client'] = directory.full_names[str(uid)]
            owners[route_key(row)] = (UUID(str(payments.client_root(directory,uid))), uid)
            owner_rows[route_key(row)] = row
        else:
            row['manager_reason'] = '匹配到多个客户，需指定' if ambiguous else '未匹配客户'
    if not owners and not participants and not special:
        return {}
    roots={root for root,_ in owners.values()}|{root for group in ambiguous_clients.values() for root,_ in group}
    states = responsibility_states(db, roots)[0] if roots else {}
    people = {str(p.id): p.full_name or p.username for p in managers(db)}
    result = {}
    def primaries(root,uid):
        primary = states.get(('sub_client', str(uid)), {}).get('primaries') if uid != root else None
        if not primary and str(uid) in directory.parents:
            primary = states.get(('sub_client', directory.parents[str(uid)]), {}).get('primaries')
        return primary or states.get(('client', str(root)), {}).get('primaries', [])
    for key, (root, uid) in owners.items():
        primary=primaries(root,uid)
        result[key] = (str(uid), {m['id']: people[m['id']] for m in primary if m.get('id') in people})
        if not result[key][1]:
            owner_rows[key]['manager_reason'] = '客户主负责人无法接收通知' if primary else '客户未设置主负责人'
    if special:
        boss=db.query(AppUser).filter_by(username='williamzhao',is_active=True,is_deleted=False).first()
        for key,route in special.items():
            if route in ZHAO_ONLY:
                assigned={str(boss.id):boss.full_name or boss.username} if boss else {}
            elif route==DISCUSS[2]:
                assigned=dict(people)
            else:
                assigned={m['id']:people[m['id']] for pair in ambiguous_clients[key] for m in primaries(*pair) if m.get('id') in people}
                if not assigned and boss:
                    assigned={str(boss.id):boss.full_name or boss.username}
                    owner_rows[key]['manager_reason']='客户未设置主负责人'
            result[key]=(None,assigned)
    for key, invited in participants.items():
        if special.get(key) in ZHAO_ONLY:
            continue
        uid, assigned = result.get(key,(None,{}))
        result[key] = (uid, {**assigned, **{i:people[i] for i in invited if i in people}})
    for row in rows:
        saved=row.get('delivery') or {}
        if saved.get('fingerprint')!=identity(row) or not saved.get('transfers'):
            continue
        key=route_key(row)
        uid,assigned=result.get(key,(None,{}))
        if uid!=saved.get('client'):
            continue
        assigned=dict(assigned)
        for move in saved['transfers']:
            assigned.pop(move['from_id'],None)
            if move['to_id'] in people:
                assigned[move['to_id']]=people[move['to_id']]
        result[key]=(uid,assigned)
    return result


def notify_new_clients(db, client_ids):
    """仅分派已保存的未匹配流水，不重跑 OCR、付款匹配或入账。"""
    from sqlalchemy import inspect
    if not client_ids or not inspect(db.connection()).has_table(Receipt.__tablename__):
        return
    from models import Client,SubClient
    keys={payments.client_key(name) for model in (Client,SubClient)
          for pair in db.query(model.client_name,model.english_name).filter(model.id.in_([UUID(i) for i in client_ids]))
          for name in pair if name}
    if not keys:
        return
    prefixes={p for k in keys if (p:=payments.payer_prefix(k))}
    directory=None
    def affected(row):
        nonlocal directory
        key=payments.client_key(row.get('payer'))
        if key not in keys and payments.payer_prefix(key) not in prefixes:
            return False
        if (row.get('target') or row.get('similar') or row.get('payer_review') or masked_payer(row)
                or row.get('amount_candidates') or manual_client(row) or not pending(row)
                or _summary_status(row)!='未匹配客户' or kind(row)=='仅金额匹配'):
            return False
        saved=row.get('delivery') or {}
        if saved.get('final') or saved.get('transfers') or saved.get('thread_owners') or row.get('amount_only'):
            return False
        if directory is None:
            directory=payments.client_directory(db)
        ids=payments.payer_ids(directory,row.get('payer') or '')
        return len(ids)==1 and str(ids[0]) in client_ids and not (saved.get('client') and saved.get('managers'))
    if db.get_bind().dialect.name=='postgresql':
        from sqlalchemy import func,select,true
        from sqlalchemy import case
        array=Receipt.results[payments.KEY]
        entry=func.json_array_elements(case((func.json_typeof(array)=='array',array),else_=func.json_build_array())).table_valued('value').lateral()
        projection=select(Receipt.id,entry.c.value.op('->>')('payer')).select_from(Receipt).join(entry,true()).where(
            entry.c.value.op('->>')('target').is_(None),entry.c.value.op('->>')('fingerprint').is_not(None))
        wanted={str(uid) for uid,payer in db.execute(projection) if payments.client_key(payer) in keys or payments.payer_prefix(payer) in prefixes}
    else:
        wanted={r['receipt'] for r in payments.records(db) if affected(r)}
    if not wanted:
        return
    payments.lock(db)
    targets=db.query(Receipt).filter(Receipt.id.in_([UUID(i) for i in wanted])).order_by(Receipt.id).with_for_update().all()
    selected=[(receipt,dict(entry,account=receipt.account)) for receipt in targets
              for entry in receipt.results.get(payments.KEY,[]) if affected(dict(entry,account=receipt.account))]
    routing=recipients(db,[r for _,r in selected])
    affected_rows=[]
    tasks=[]
    notices=set()
    for receipt,r in selected:
        client,people=routing.get(route_key(r),(None,{}))
        if client in client_ids and people:
            tasks.extend(plan_discussions(db,receipt,[r],routing))
            pushes=dispatch_image(db,receipt,r['image'],[r],routing,only_line=r['line'])
            notices.update(UUID(str(payload['id'])) for _,payload in pushes)
            affected_rows.append(r)
            db.flush()
    if affected_rows:
        pushes=[(n.recipient_user_id,NotificationResponse.model_validate(n).model_dump(mode='json'))
                for n in db.query(AppNotification).filter(AppNotification.id.in_(notices))]
        commit_and_publish(db,pushes,affected_rows)
        for task in tasks:
            creator=db.get(AppUser,db.get(Receipt,task[0]).created_by)
            publish_discussions(db,creator,[task])


def install_client_notifications(factory):
    from sqlalchemy import event,inspect
    from client_primary_managers import ClientPrimaryManagerChange,MODELS
    from client_account_manager import ClientAccountManager
    from models import Client,SubClient,Consultation
    models=(*MODELS.values(),ClientAccountManager,Consultation)
    key='_new_client_incoming'

    @event.listens_for(factory,'after_flush')
    def collect(session,context):
        for item in [*session.new,*session.dirty]:
            if isinstance(item,(Client,SubClient)) and item in session.new:
                ids=[item.id]
            elif isinstance(item,ClientPrimaryManagerChange):
                ids=[item.owner_id]
            elif isinstance(item,models) and (item in session.new or any(
                    attr.history.has_changes() for attr in inspect(item).attrs
                    if attr.key in ('client_id','sub_client_id','manager_id','customer_service_id','client_manager_id'))):
                ids=[getattr(item,'client_id',None),getattr(item,'sub_client_id',None)]
            else:
                continue
            session.info.setdefault(key,set()).update(str(i) for i in ids if i)

    @event.listens_for(factory,'after_rollback')
    def discard(session):
        if not session.in_nested_transaction():
            session.info.pop(key,None)

    @event.listens_for(factory,'after_commit')
    def deliver(session):
        if session.in_nested_transaction():
            return
        ids=session.info.pop(key,None)
        if ids:
            try:
                with factory(bind=session.get_bind()) as db:
                    notify_new_clients(db,ids)
            except Exception:
                logging.getLogger(__name__).exception('客户已保存，待核流水通知失败，可从进账核对补发')


def registration_review(row):
    from icbc_matching import PENDING
    def suspect(item):
        return item.get('reason') == PENDING and item.get('target') and item.get('registered_link')
    if suspect(row):
        return '待确认'
    original = next((r for r in reversed(row.get('history') or []) if suspect(r)), None)
    if not original:
        return ''
    if row.get('resolution') == '已取消核对':
        return '已撤销'
    if not row.get('target') or row.get('reason'):
        return '待重新核对'
    if (original['target']['key'] == row['target']['key'] and
            original['registered_link'].get('payment_id') and
            original['registered_link']['payment_id'] == (row.get('registered_link') or {}).get('payment_id')):
        return '已确认原关联'
    return '已调整匹配'


def _display_owners(db, rows):
    """只补充展示信息，不更新已保存的通知、分派和权限。"""
    from models import SubClient
    from sqlalchemy import JSON, func, type_coerce
    clients = defaultdict(list)
    threads = defaultdict(list)
    for row in rows:
        uid = row.pop('_profile_client', None)
        if uid:
            try:
                clients[UUID(str(uid))].append(row)
            except ValueError:
                pass
        ref = (row.get('delivery') or {}).get('thread_ref')
        if ref and row.get('receipt'):
            threads[row['receipt'], str(ref)].append(row)
    if clients:
        parents = dict(db.query(SubClient.id,SubClient.parent_client_id)
                       .filter(SubClient.id.in_(list(clients))).all())
        roots = {parents.get(uid,uid) for uid in clients}
        states = responsibility_states(db,roots)[0]
        for uid, group in clients.items():
            primary = states.get(('sub_client',str(uid)),{}).get('primaries') if uid in parents else None
            primary = primary or states.get(('client',str(parents.get(uid,uid))),{}).get('primaries',[])
            for row in group:
                row['profile_manager_names'] = [m['name'] for m in primary if m.get('name')]
    if not threads:
        return
    # 仅提取子会话创建信息，不传输聊天正文或整个会话。
    links = func.json_each(Receipt.results['_incoming_threads']).table_valued('key','value',joins_implicitly=True)
    link = type_coerce(links.c.value, JSON)
    items = db.query(Receipt.id,link['client_id'].as_string(),link['sender'].as_string(),
                     link['owners'],link['names']).select_from(Receipt,links).filter(
                         Receipt.id.in_({UUID(r) for r,_ in threads})).all()
    senders = {str(uid):name or username for uid,name,username in
               db.query(AppUser.id,AppUser.full_name,AppUser.username).filter(
                   AppUser.id.in_({UUID(sender) for _,_,sender,_,_ in items if sender}))}
    for receipt,ref,sender,owners,names in items:
        for row in threads.get((str(receipt),ref),()):
            row['thread_sender'] = senders.get(sender)
            row['thread_recipients'] = dict(zip(owners or [],names or []))


def decorate_rows(db, rows, user, *, saved_only=False):
    # 打开窗口时以当时保存的通知对象为准，不按当前档案重新认领客户。
    routing = {} if saved_only else recipients(db, [r for r in rows if not r.get('archived_override')])
    # 老通知只保存了客户 ID。仅批量补齐星号户名对应的名称，不重新匹配或重新分派。
    labels = {}
    if saved_only:
        ids = set()
        for row in rows:
            saved = row.get('delivery') or {}
            if (row.get('mask_priority') and saved.get('client') and not saved.get('client_name')
                    and saved.get('fingerprint') == identity(row)):
                ids.add(UUID(saved['client']))
        if ids:
            from models import Client, SubClient
            labels = {str(uid):name for uid,name in db.query(Client.id,Client.client_name).filter(
                Client.id.in_(ids)).union_all(db.query(SubClient.id,SubClient.client_name).filter(SubClient.id.in_(ids)))}
    originals = defaultdict(list)
    for old in rows:
        if old.get('source_line') and not old.get('archived_override'):
            originals[old['receipt'],old['image']].append(old)
    for row in rows:
        delivery = row.get('delivery') or {}
        if saved_only:
            saved = delivery if delivery.get('fingerprint') == identity(row) else {}
            uid = saved.get('client')
            row['assigned_client'] = saved.get('client_name') or labels.get(uid)
            people = saved.get('managers', {})
            row['manager_reason'] = saved.get('manager_reason')
        else:
            uid, people = routing.get(route_key(row),(None,{}))
        if masked_payer(row) and not manual_client(row) and not row.get('payer_review'):
            uid = None
            if not delivery.get('transfers'):
                people = {k:v for k,v in people.items() if k in delivery.get('thread_owners',[])}
            row['manager_reason']='星号户名，不自动指定主负责人'
        matched = bool(uid or row.get('matched_client') or row.get('no_projects')
                       or (row.get('target') or {}).get('client'))
        ambiguous = row.get('manager_reason') == '匹配到多个客户，需指定'
        if matched and not uid and not ambiguous and row.get('manager_reason') == '未匹配客户':
            row.pop('manager_reason')
        if not people and not row.get('manager_reason'):
            if matched:
                row['manager_reason'] = '未记录客户主负责人'
            elif _summary_status(row) == '未匹配客户':
                row['manager_reason'] = '未匹配客户'
            else:
                row['manager_reason'] = '未记录客户归属'
        row['_profile_client'] = uid or (row.get('target') or {}).get('client') or manual_client(row)
        row.update(can_designate=not uid and (masked_payer(row) or not delivery.get('client') and (not matched or ambiguous)),
                   registration_review=registration_review(row), review_kind=kind(row), assignable=pending(row), assignment_token=identity(row),
                   primary_managers=people, notified=bool(delivery.get('sent_at') and people
                   and delivery.get('client')==uid and delivery.get('fingerprint')==identity(row)
                   and people.keys() <= delivery.get('managers',{}).keys()))
        if not saved_only and row.get('recheck_conflict') and not row.get('conflict_originals'):
            old = originals[row['receipt'],row['image']]
            row['conflict_originals'] = [payments.conflict_snapshot(r) for r in
                payments.conflict_candidates(row,old,row['account'])]

    if db is not None:
        _display_owners(db, rows)


def notice_id(image, owner, recipient):
    return uuid5(NAMESPACE_URL, f'incoming-review/{image}/{owner}/{recipient}')


def plan_discussions(db,receipt,rows,routing):
    from incoming_thread_ranking import plans
    eligible=[]
    for row in rows:
        delivery=row.get('delivery') or {}
        if (not pending(row) or masked_payer(row) or row.get('dispatch_reason') in ZHAO_ONLY
                or (delivery.get('fingerprint')==identity(row) and
                    (delivery.get('thread_ref') or delivery.get('final') or delivery.get('transfers')))):
            continue
        if (routing.get(route_key(row),(None,{}))[1] or kind(row) in ('仅金额匹配','近似匹配')):
            eligible.append(row)
    if not eligible:
        return []
    staff={str(p.id):p.full_name or p.username for p in managers(db).order_by(AppUser.username)}
    choices=plans(db,receipt,eligible,staff)
    tasks=[]
    for row in eligible:
        key=route_key(row)
        client,original=routing.get(key,(None,{}))
        if row.get('dispatch_reason')==DISCUSS[2]:
            chosen,scope=staff,'all'
        elif row['line'] in choices:
            chosen,scope=choices[row['line']]
        else:
            # 旧流水没有可验证的明细，不把快照缺失当作四个选项卡都为空。
            chosen={k:v for k,v in original.items() if k in staff}
            if len(chosen)<2 and row.get('dispatch_reason') not in DISCUSS:
                continue
            scope='original'
        if not chosen:
            continue
        row['auto_owners']=list(chosen)
        row['thread_scope']=scope
        routing[key]=(client,{**original,**chosen})
        tasks.append((receipt.id,UUID(row['image']),row['line'],identity(row),list(chosen)))
    return tasks


def publish_discussions(db,actor,tasks):
    if not tasks or not actor:
        return
    from incoming_threads import start_automatic
    for task in tasks:
        try:
            start_automatic(db,actor,*task)
        except Exception:
            db.rollback()
            logging.getLogger(__name__).exception('进账核对已保存，自动创建子会话失败，原表第 %s 行',task[2])


def commit_image(db, receipt, image, *, remind_line=None, actor=None, only_line=None, auto_threads=False):
    from incoming_threads import refresh_thread_statuses
    refresh_thread_statuses(receipt,image,only_line)
    db.flush()
    payments.refresh(db)
    rows = [dict(r,account=receipt.account) for r in receipt.results.get(payments.KEY, [])
            if r['image']==str(image) and (only_line is None or r['line']==only_line)]
    if only_line is None and any(r.get('delivery') and (not r.get('fingerprint') or
           r.get('reason') in (payments.NO_PROJECTS,payments.NO_AMOUNT_MATCH)) for r in rows):
        rows = [dict(r) for r in display_rows(db)
                if r['receipt']==str(receipt.id) and r['image']==str(image)]
    prepare_amounts(db,rows,actor)
    if not any(pending(r) or r.get('delivery') for r in rows):
        db.commit()
        return
    payments.show_duplicate_payments(rows, payments.records(db))
    routing = recipients(db, [r for r in rows if pending(r)])
    tasks=plan_discussions(db,receipt,rows,routing) if auto_threads and actor else []
    pushes = dispatch_image(db, receipt, str(image), rows, routing, remind_line, only_line=only_line)
    commit_and_publish(db, pushes, rows)
    # 聊天失败不能回滚已完成的核对或触发第二次入账。
    publish_discussions(db,actor,tasks)


def dispatch_image(db, receipt, image, rows, routing, remind_line=None, *, only_line=None,transfer_to=None):
    """在流水锁内合并通知，已有截图再次提取不重复提醒。"""
    entries = list(receipt.results.get(payments.KEY, []))
    selected = {row['line']: row for row in rows}
    groups = defaultdict(list)
    changed = {transfer_to} if transfer_to else set()
    moment = now()
    for i, entry in enumerate(entries):
        if entry['image'] != image:
            continue
        if only_line is not None and entry['line'] != only_line:
            # 同图通知按人汇总。其他行只读上次保存的接收人，不重新匹配、分配或提醒。
            saved = entry.get('delivery') or {}
            if saved.get('fingerprint') == identity(entry) and pending(dict(entry,account=receipt.account)):
                for owner in saved.get('managers',{}):
                    if masked_payer(entry) and not entry.get('payer_review') and not manual_client(entry) and owner not in saved.get('thread_owners',[]) and not saved.get('transfers'):
                        continue
                    if not saved.get('final') or owner==saved['final']['owner_id']:
                        groups[owner].append(entry)
            continue
        if entry['line'] not in selected:
            continue
        row = selected[entry['line']]
        old = row.get('delivery') or {}
        entry = entries[i] = dict(entry)
        if not pending(row):
            continue
        uid, people = routing.get(route_key(row), (None, {}))
        keep_thread = old.get('thread_ref') and (not old.get('client') or (masked_payer(row) and old.get('thread_owners')))
        if old.get('fingerprint') != identity(row) or (old.get('client') != uid and not keep_thread):
            old = {}
        entry['delivery'] = dict(**{k:old[k] for k in ('thread_owners','thread_ref','final','transfers') if k in old},
                                 auto_owners=row.get('auto_owners',old.get('auto_owners',[])),
                                 thread_scope=row.get('thread_scope',old.get('thread_scope')),
                                 dispatch_reason=row.get('dispatch_reason'),
                                 client=uid, client_name=row.get('assigned_client'), status=kind(row), fingerprint=identity(row), managers=people,
                                 manager_reason=row.get('manager_reason') if not people else None,
                                 events=old.get('events', []), notes=old.get('notes', []), sent_at=old.get('sent_at') or
                                 (moment.isoformat() if people else None))
        for owner in people:
            if old.get('final') and owner!=old['final']['owner_id']:
                continue
            groups[owner].append(entry)
            if (owner not in old.get('managers', {}) or row['line'] == remind_line
                    or old.get('dispatch_reason')!=row.get('dispatch_reason')
                    or old.get('status','未匹配结算单元') != kind(row)):
                changed.add(owner)
    receipt.results = {**receipt.results, payments.KEY: entries}
    pushes = []
    notices = {n.id:n for n in db.query(AppNotification).filter_by(
        notification_type='incoming_review', related_entity_id=UUID(image)).with_for_update()}
    completed = confirmation_counts(entries,image)
    active = set()
    if groups:
        boss = db.query(AppUser).filter_by(username='williamzhao', is_active=True, is_deleted=False).first()
        observers=set()
        if any(i['delivery'].get('transfers') for items in groups.values() for i in items):
            observers={str(uid) for uid, in db.query(AppUser.id).filter(AppUser.is_active.is_(True),
                AppUser.is_deleted.is_(False),department_condition(db,ADMIN_DEPARTMENT_NAMES))}
        for owner, items in groups.items():
            name = items[0]['delivery']['managers'][owner]
            counts = [f'{count} 笔{status}' for status in dict.fromkeys(i['delivery'].get('status','待核实') for i in items)
                      if (count := sum(item['delivery'].get('status','待核实') == status for item in items))]
            detail = '、'.join(counts)
            audience={owner}
            if boss and any(i['delivery'].get('dispatch_reason')!=DISCUSS[2] for i in items):
                audience.add(str(boss.id))
            moves=[m for i in items for m in i['delivery'].get('transfers',[]) if m['to_id']==owner]
            if moves:
                audience.update(observers)
            reasons=list(dict.fromkeys(i['delivery'].get('dispatch_reason') for i in items if i['delivery'].get('dispatch_reason')))
            for recipient in audience:
                key = notice_id(image, owner, recipient)
                active.add(key)
                notice = notices.get(key)
                if notice is None:
                    notice = AppNotification(id=key, recipient_user_id=UUID(recipient),
                                             related_entity_id=UUID(image), notification_type='incoming_review')
                    db.add(notice)
                notice.title = f'进账核对 · {name} · {BANKS[receipt.account]}'
                notice.content = f'截图 {image[:8]} · {detail}，请核实。'
                if any(i['delivery'].get('status')==REFUND_STATUS for i in items):
                    notice.content = f'截图 {image[:8]} · {detail}。{REFUND_HINT}。'
                if reasons:
                    notice.content+='、'.join(reasons)+'。'
                if moves:
                    move=max(moves,key=lambda m:m['at'])
                    notice.content+=f"{move['from_name']} 已转交给 {name}。"
                if any(i['delivery'].get('auto_owners') for i in items):
                    notice.content+='请在该笔流水的子会话中沟通。'
                if remind_line is not None:
                    notice.content += '行政与财务部已补充说明。'
                if completed.get(owner):
                    notice.content += f'人工已核对 {completed[owner]} 笔。'
                if owner in changed or not notice.created_at:
                    notice.created_at = moment.replace(tzinfo=None)
                    notice.is_read = False
                    notice.read_at = None
                    pushes.append((UUID(recipient), NotificationResponse.model_validate(notice).model_dump(mode='json')))
    for key, notice in notices.items():
        if key not in active:
            done = next((n for uid,n in completed.items() if notice_id(image,uid,notice.recipient_user_id)==key),0)
            detail = f'人工已核对 {done} 笔。' if done else ''
            notice.content = f'截图 {image[:8]} · {detail}当前已无待核流水。'
    return pushes


def confirmed_managers(row):
    delivery = row.get('delivery') or {}
    if (row.get('target') and not row.get('reason') and row.get('reviewer')
            and delivery.get('fingerprint') == identity(row)):
        return delivery.get('confirmed_managers', {})
    return {}


def confirmation_counts(entries,image):
    counts=defaultdict(int)
    for entry in entries:
        if entry['image']==str(image) and not entry.get('excluded'):
            for owner in confirmed_managers(entry):
                counts[owner]+=1
    return counts


def commit_confirmation(db, receipt, image, line, user):
    """只完成本笔。原铃铛按截图、接收人更新，不重新分派同图其他行。"""
    entries = list(receipt.results[payments.KEY])
    index = next(i for i,r in enumerate(entries) if r['image']==str(image) and r['line']==line)
    row = entries[index]
    delivery = dict(row.get('delivery') or {})
    if not row.get('target') or row.get('reason'):
        return commit_image(db,receipt,image,only_line=line)
    people = dict(delivery.get('managers',{}))
    for move in delivery.get('transfers',[]):
        people[move['from_id']] = move['from_name']
        people[move['to_id']] = move['to_name']
    if delivery:
        delivery.update(confirmed_managers=people, fingerprint=identity(row))
        entries[index] = row = dict(row,delivery=delivery)
        receipt.results={**receipt.results,payments.KEY:entries}
    from incoming_threads import announce_confirmation
    affected = announce_confirmation(db,receipt,row,user,people)
    if people:
        pending_counts = defaultdict(int)
        done_counts = confirmation_counts(entries,image)
        for entry in entries:
            if entry['image']!=str(image):
                continue
            saved=entry.get('delivery') or {}
            if saved.get('fingerprint')!=identity(entry):
                continue
            if pending(dict(entry,account=receipt.account)):
                for owner in saved.get('managers',{}):
                    if not saved.get('final') or saved['final']['owner_id']==owner:
                        pending_counts[owner]+=1
        notices=db.query(AppNotification).filter_by(notification_type='incoming_review',
            related_entity_id=UUID(str(image))).with_for_update().all()
        for notice in notices:
            owner=next((uid for uid in people if notice_id(image,uid,notice.recipient_user_id)==notice.id),None)
            if not owner:
                continue
            remaining=pending_counts[owner]
            tail=f'另有 {remaining} 笔待核流水。' if remaining else '当前已无待核流水。'
            notice.content=f'截图 {str(image)[:8]} · 人工已核对 {done_counts[owner]} 笔。{tail}'
            affected.add(notice.recipient_user_id)
    payments.refresh(db)
    commit_and_publish(db,[],[row],extra_recipients=affected)


def commit_and_publish(db, pushes, rows, *, extra_recipients=()):
    # 只通知相关会话重新查询。流水、匹配结果和说明仍由接口逐笔鉴权。
    recipients = {UUID(uid) for row in rows for uid in (row.get('delivery') or {}).get('managers', {})}
    recipients.update(uid for uid, _ in pushes)
    recipients.update(extra_recipients)
    if rows or pushes:
        recipients.update(uid for uid, in db.query(AppUser.id).filter(
            AppUser.is_active.is_(True), AppUser.is_deleted.is_(False),
            AppUser.username.in_(SUPERVISORS) |
            department_condition(db, ADMIN_DEPARTMENT_NAMES)))
    db.commit()
    if recipients:
        try:
            broadcast_to_users(recipients, {'type':'incoming_assignments_changed'})
        except Exception:
            logging.getLogger(__name__).exception('进账状态已保存，实时刷新失败')
    for recipient, payload in pushes:
        try:
            dispatch_personal_message(recipient, {'type': 'notification', 'notification': payload})
        except Exception:
            logging.getLogger(__name__).exception('进账核对通知已保存，实时推送失败')


def authorized_rows(db, user, rows, *, include_matched=False, observe=False, inbox_results=False):
    boss, observer = _assignment_access(db, user, observe)
    yield from _visible_rows(db, user, rows, boss, observer, include_matched, inbox_results=inbox_results)


def _assignment_access(db, user, observe):
    boss = supervisor(user)
    hr = not boss and can_manage_hr(db, user)
    if not boss and not hr and managers(db).filter(AppUser.id == user.id).first() is None:
        raise HTTPException(403, '仅指定客户经理可查看待核流水')
    return boss, observe and hr


def _visible_rows(db, user, rows, boss, observer, include_matched, directory=None, *, inbox_results=False):
    rows = [r for r in rows if (pending(r) or (include_matched and (r.get('target') or r.get('legacy_project')) and not r.get('excluded')))
            and r.get('delivery') and
            (boss or observer or str(user.id) in r['delivery']['managers'] or (inbox_results and str(user.id) in confirmed_managers(r)))]
    routing = recipients(db, [r for r in rows if not inbox_results or not confirmed_managers(r)], directory=directory)
    for r in rows:
        # 已完成的记录仅供原接收人查看；待办和写操作仍校验实时分派。
        if inbox_results and include_matched and (confirmed := confirmed_managers(r)):
            for owner,name in confirmed.items():
                if boss or observer or owner==str(user.id):
                    yield owner,name,r
            continue
        delivery = r['delivery']
        uid, people = routing.get(route_key(r), (None, {}))
        if uid != delivery['client'] or delivery['fingerprint'] != identity(r):
            continue
        for owner in people.keys() & delivery['managers'].keys():
            if boss or observer or owner == str(user.id):
                yield owner, people[owner], r


@router.post('/dispatch')
def dispatch_pending(db=Depends(get_db), user=Depends(write)):
    # 对已有的待核流水补发。按实时客户归属校验，和截图导入使用同一把事务锁。
    if not can_manage_hr(db,user):
        raise HTTPException(403, '仅行政与财务部可分派进账')
    payments.lock(db)
    rows = [dict(r) for r in display_rows(db)]
    prepare_amounts(db,rows,user)
    rows = [r for r in rows if pending(r)]
    payments.show_duplicate_payments(rows, payments.records(db))
    grouped = defaultdict(list)
    routing = recipients(db, [r for r in rows if pending(r)])
    for row in rows:
        if pending(row):
            grouped[row['receipt'],row['image']].append(row)
    pushes = []
    updated = 0
    affected = []
    tasks=[]
    for (uid,image), items in grouped.items():
        if not any(not r.get('delivery') or
                   r['delivery'].get('status','未匹配结算单元') != kind(r) or
                   (r['delivery'].get('client'),r['delivery']['managers']) != routing.get(route_key(r), (None,{}))
                   for r in items):
            continue
        receipt = db.query(Receipt).filter_by(id=UUID(uid)).with_for_update().first()
        tasks.extend(plan_discussions(db,receipt,items,routing))
        updated += 1
        affected.extend(items)
        pushes.extend(dispatch_image(db,receipt,image,items,routing))
    commit_and_publish(db,pushes,affected)
    publish_discussions(db,user,tasks)
    return dict(sent=len(pushes), updated=updated)


def _result_fields(row):
    # 与行政与财务部共用结果展示，只投影核对依据，不下发其他客户候选、签名、原图或通知名单。
    fields = ('payer','amount','currency','at','date_only','reason','resolution','stage','mid_no',
              'mask_priority','masked_payer','matched_client','amount_only','registration_checked',
              'match_details','amount_comparison','difference_reason','recognition_issue',
              'name_review','short_name_review','sub_client_review','shop_payment_amount','shop_actual_amount','icbc_detail_amount',
              'icbc_transaction_amount','reviewer','reviewed_at','processed_at','match_note','duplicate_detected_at')
    result = {k:row[k] for k in fields if k in row}
    if row.get('proof_recommended'):
        result['proof_recommended'] = True
    for key in ('target','removed_target'):
        if row.get(key):
            result[key] = {k:row[key][k] for k in ('key','label','period','clientName','module','currency',
                'match_basis','matched_order','remaining_after','possible_deposit_refund','deposit_amount',
                'deposit_currency','mid_no','missing_projects','dispatch_cycle') if k in row[key]}
    if link := row.get('registered_link'):
        result['registered_link'] = {k:link[k] for k in ('payment_id','method','stage_label','amount',
            'currency','start_date','end_date','time','is_range','conversion') if k in link}
    return result


@router.get('/{uid}/{image}/{line}/original')
def assignment_original(uid:UUID,image:UUID,line:int,manager_id:UUID,db=Depends(get_db),user=Depends(read)):
    from fastapi.responses import Response
    import editor_screenshot_service as screenshots
    receipt = db.get(Receipt,uid)
    entry = next((r for r in (receipt.results or {}).get(payments.KEY,[])
                  if r['image']==str(image) and r['line']==line),None) if receipt else None
    if not entry or not any(owner==str(manager_id) for owner,_,_ in authorized_rows(
            db,user,[dict(entry,receipt=str(uid),account=receipt.account)],include_matched=True,observe=True)):
        raise HTTPException(403,'无权查看该笔流水截图')
    original = db.get(screenshots.Image,image)
    if not original or not original.blob_sha256 or (
            original.expires_at and screenshots.api_time(original.expires_at)<=screenshots.now()):
        raise HTTPException(404,'原截图不存在或已过期')
    blob = db.get(screenshots.Blob,original.blob_sha256)
    if not blob or blob.content_type not in ('image/png','image/jpeg','image/webp','image/gif','image/bmp'):
        raise HTTPException(404,'原截图不可用')
    return Response(bytes(blob.content),media_type=blob.content_type,
                    headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})


@router.get('/{uid}/{image}/{line}/comparison')
def comparison(uid:UUID,image:UUID,line:int,version:str='',manager_id:UUID|None=None,
               db=Depends(get_db),user=Depends(read),mode:Literal['saved','current','orders']='saved'):
    from incoming_comparisons import read_details, display_update
    admin = can_manage_hr(db,user)
    if not admin and not can_receive(db,user):
        raise HTTPException(403,'无权查看核对明细')
    receipt = db.query(Receipt).filter_by(id=uid).first()
    entry = next((r for r in (receipt.results or {}).get(payments.KEY,[])
                  if r['image']==str(image) and r['line']==line),None) if receipt else None
    if not entry:
        raise HTTPException(404,'流水不存在')
    row = dict(entry,receipt=str(uid),account=receipt.account)
    if not admin or manager_id:
        if not row.get('delivery') or not any(owner==str(manager_id) for owner,_,_ in
                authorized_rows(db,user,[row],include_matched=True,observe=True)):
            raise HTTPException(403,'无权查看该笔通知')
    fields = display_update(row,receipt.results.get('_comparison_details',{}).get('_display'))
    if fields and version and version == fields.get('comparison_ref'):
        return read_details(db,user,receipt,{**row,**fields},assigned=not admin and not supervisor(user),mode=mode,display=True)
    if version != (row.get('comparison_ref') or row.get('processed_at') or ''):
        raise HTTPException(409,'核对结果已更新，请刷新后查看')
    return read_details(db,user,receipt,row,assigned=not admin and not supervisor(user),mode=mode)


@router.get('')
def inbox(db=Depends(get_db), user=Depends(read)):
    boss, observer = _assignment_access(db, user, True)
    previous = payments.records(db)
    selected = [r for r in previous if r.get('delivery') and
                (boss or observer or str(user.id) in r['delivery']['managers'])]
    directory = payments.client_directory(db) if selected else None
    rows = display_rows(db, selected=selected, directory=directory) if selected else []
    # Duplicate detection needs payments outside the current user's assignments.
    payments.show_duplicate_payments(rows, previous)
    items, matched = [], []
    binding_directory = None
    for owner, name, row in _visible_rows(db, user, rows, boss, observer, True, directory, inbox_results=True):
        item = {k: row.get(k) for k in ('account','receipt','image','line','transaction_no','payer','amount','currency','at',
                                        'fingerprint','reviewed_at','edited_at','reason')}
        item.update(status=kind(row), registration_review=registration_review(row), assignment_token=identity(row), assigned_client=row.get('assigned_client') or row.get('delivery',{}).get('client_name'),
                    possible_income=row.get('possible_income') or row.get('unverified_amount'), manager_id=owner, manager=name, bank=BANKS[row['account']],
                    notice_id=str(notice_id(row['image'], owner, user.id)))
        final = row['delivery'].get('final')
        item.update(final=final,thread_ref=row['delivery'].get('thread_ref'),own_assignment=owner==str(user.id),
                    activity=row['delivery']['events'] if observer or supervisor(user) else [],
                    readonly=observer and owner!=str(user.id),transfers=row['delivery'].get('transfers',[]),
                    dispatch_reason=row['delivery'].get('dispatch_reason'))
        if final and pending(row) and owner!=final['owner_id']:
            matched.append(dict(item,reviewer=final['actor'],label='已填写，待核对入账',filled_only=True,
                                match_note=final['text'],matched_at=final['at']))
            continue
        item['replies'] = [e for e in row['delivery']['events'] if e['action']=='核对说明']
        if row.get('legacy_project'):
            matched.append(dict(item, reviewer=row['reviewer'], label='新系统以前的项目',
                                match_note=row['legacy_project'], matched_at=row['reviewed_at']))
            continue
        if refund_review(row) and final:
            matched.append(dict(item,reviewer=final['actor'],label=REFUND_HINT,match_note=final['text'],matched_at=final['at']))
            continue
        if row.get('target') and not pending(row):
            matched.append(dict(item, match_status=_summary_status(row), reviewer=row.get('reviewer') or '系统',
                                label=row['target'].get('label'), stage=row.get('stage'),
                                match_note=row.get('match_note'), matched_at=row.get('reviewed_at') or row.get('processed_at')))
            continue
        item.update(_result_fields(row),match_status=_summary_status(row),review_kind=kind(row),refund_review=refund_review(row),
                    comparison_restricted=not observer and not supervisor(user),
                    comparison_ref=row.get('comparison_ref'),history=[_result_fields(h) for h in row.get('history',[])])
        if row.get('target'):
            item['current_label'] = row['target'].get('label')
            if row.get('registered_link'):
                from incoming_bindings import preview
                if binding_directory is None:
                    binding_directory = payments.client_directory(db)
                item['binding_preview'] = preview(row,row['target'],binding_directory,payments.records(db))
        items.append(dict(item,
                          acknowledged=any(e['action']=='确认收到' and e['actor_id']==owner and
                                           (not row['delivery']['notes'] or e['at']>=row['delivery']['notes'][-1]['at'])
                                           for e in row['delivery']['events']),
                          notes=row['delivery']['notes'], sent_at=row['delivery']['sent_at']))
    from incoming_comparisons import attach_display_updates
    attach_display_updates(db,items)
    return dict(supervisor=supervisor(user),observer=observer, items=sorted(items, key=lambda r:r['sent_at'], reverse=True),
                matched=sorted(matched,key=lambda r:r['matched_at'] or '',reverse=True))


class Note(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    fingerprint: str


def locked_receipt(db, uid):
    payments.lock(db)
    receipt = db.query(Receipt).filter_by(id=uid).populate_existing().with_for_update().first()
    if not receipt:
        raise HTTPException(404, '流水不存在')
    return receipt


@router.get('/transfer-options')
def transfer_options(db=Depends(get_db),user=Depends(write)):
    if not can_receive(db,user):
        raise HTTPException(403,'无权查看转交名单')
    return [dict(id=str(p.id),name=p.full_name or p.username,account=p.username)
            for p in managers(db).order_by(AppUser.username) if p.id!=user.id]


class Transfer(BaseModel):
    fingerprint: str
    recipient: UUID
    note: str = Field(default='',max_length=1000)


@router.post('/{uid}/{image}/{line}/transfer')
def transfer(uid:UUID,image:UUID,line:int,data:Transfer,db=Depends(get_db),user=Depends(write)):
    receipt,(_,name,row)=locked_assignment(db,user,uid,image,line,data.fingerprint,user.id)
    delivery=row['delivery']
    person=managers(db).filter(AppUser.id==data.recipient).first()
    if not person or person.id==user.id:
        raise HTTPException(422,'请选择客户部或销售部的其他在职人员')
    if delivery.get('final'):
        raise HTTPException(409,'已确认负责，不能转交')
    to_name=person.full_name or person.username
    if delivery.get('thread_ref'):
        from incoming_threads import invite_transferee
        invite_transferee(db,receipt,delivery['thread_ref'],user,person)
    move=dict(from_id=str(user.id),from_name=name,to_id=str(person.id),to_name=to_name,
              at=now().isoformat(),note=data.note.strip())
    record_event(receipt,row,user,name,'转交',f"{name} → {to_name} {move['note']}".strip())
    entries=list(receipt.results[payments.KEY])
    i=next(i for i,r in enumerate(entries) if r['image']==str(image) and r['line']==line)
    saved=entries[i]['delivery']
    entries[i]=dict(entries[i],delivery=dict(saved,transfers=[*saved.get('transfers',[]),move]))
    receipt.results={**receipt.results,payments.KEY:entries}
    row['delivery']=entries[i]['delivery']
    routing=recipients(db,[row])
    if str(person.id) not in routing.get(route_key(row),(None,{}))[1]:
        raise HTTPException(409,'流水归属已变化，请刷新')
    pushes=dispatch_image(db,receipt,str(image),[row],routing,only_line=line,transfer_to=str(person.id))
    commit_and_publish(db,pushes,[row])
    return dict(saved=True)


@router.post('/{uid}/{image}/{line}/notes')
def annotate(uid: UUID, image: UUID, line: int, data: Note, db=Depends(get_db), user=Depends(write)):
    if not can_manage_hr(db, user):
        raise HTTPException(403, '仅行政与财务部可补充说明')
    if not data.text.strip():
        raise HTTPException(422, '请填写说明')
    receipt = locked_receipt(db, uid)
    current = [dict(r) for r in display_rows(db) if r['receipt']==str(uid)
               and r['image']==str(image) and r['line']==line]
    payments.show_duplicate_payments(current, payments.records(db))
    if not current or not pending(current[0]):
        raise HTTPException(409,'该流水已不在待核范围')
    client, people = recipients(db,current).get(route_key(current[0]),(None,{}))
    existing = current[0].get('delivery') or {}
    if not people or client != existing.get('client') or people != existing.get('managers'):
        raise HTTPException(409,'接收人员已变化，请重新打开进账核对')
    entries = list(receipt.results[payments.KEY])
    for i, row in enumerate(entries):
        if row['image'] != str(image) or row['line'] != line:
            continue
        delivery = row.get('delivery') or {}
        if not delivery.get('managers') or identity(current[0]) != data.fingerprint:
            break
        note = dict(text=data.text.strip(), author=user.full_name or user.username, at=now().isoformat())
        entries[i] = dict(row, delivery=dict(delivery, notes=[*delivery['notes'], note]))
        receipt.results = {**receipt.results, payments.KEY: entries}
        commit_image(db, receipt, image, remind_line=line)
        return note
    raise HTTPException(409, '待核流水已变化，请刷新')


def record_event(receipt, row, user, manager, action, result='', *, manager_id=None):
    entries = list(receipt.results[payments.KEY])
    index = next(i for i, entry in enumerate(entries)
                 if entry['line'] == row['line'] and entry['image'] == row['image'])
    delivery = dict(entries[index]['delivery'])
    events = delivery.get('events', [])
    stamp = delivery['notes'][-1]['at'] if delivery['notes'] else delivery['sent_at']
    if action in ('查看通知', '确认收到') and any(
            e['actor_id']==str(user.id) and e['action']==action and e['at']>=stamp for e in events):
        return
    event = dict(actor=user.full_name or user.username, actor_id=str(user.id), manager=manager,
                 action=action, at=now().isoformat(), result=result)
    delivery['events'] = [*events, event]
    if action in ('匹配成功','确认关联','新系统以前的项目') and not delivery.get('final'):
        delivery['final'] = dict(owner_id=str(manager_id or user.id),owner=manager,actor_id=str(user.id),
                                 actor=event['actor'],at=event['at'],text=entries[index].get('match_note') or result)
    entries[index] = dict(entries[index], delivery=delivery)
    receipt.results = {**receipt.results, payments.KEY: entries}


@router.post('/{uid}/{image}/receipt/{action}')
def acknowledge(uid: UUID, image: UUID, action: Literal['view','ack'], db=Depends(get_db), user=Depends(read)):
    receipt = locked_receipt(db, uid)
    rows = [dict(r) for r in display_rows(db) if r['receipt']==str(uid) and r['image']==str(image)]
    payments.show_duplicate_payments(rows, payments.records(db))
    own = [(name, r) for owner, name, r in authorized_rows(db,user,rows) if owner==str(user.id)]
    if not own:
        raise HTTPException(403, '没有可签收的待核流水')
    for name, row in own:
        record_event(receipt, row, user, name, '查看通知' if action=='view' else '确认收到')
    if db.is_modified(receipt):
        commit_and_publish(db, [], [r for _, r in own])
    else:
        db.commit()
    return dict(count=len(own))


@router.post('/{uid}/{image}/{line}')
def match(uid: UUID, image: UUID, line: int, data: Review, fingerprint: str, manager_id: UUID,
          db=Depends(get_db), user=Depends(write)):
    if data.action not in ('options', 'manual') or data.confirm_amount_only or data.amount_client_id:
        raise HTTPException(403, '仅可对分派的流水进行人工匹配')
    receipt, assignment = locked_assignment(db, user, uid, image, line, fingerprint, manager_id)
    return match_assigned(db, user, receipt, assignment, image, line, data)


def locked_assignment(db, user, uid, image, line, fingerprint, manager_id):
    receipt = locked_receipt(db, uid)
    rows = [dict(r) for r in display_rows(db) if r['receipt'] == str(uid) and
            r['image'] == str(image) and r['line'] == line and identity(r) == fingerprint]
    payments.show_duplicate_payments(rows, payments.records(db))
    assignment = next((a for a in authorized_rows(db, user, rows) if a[0]==str(manager_id)), None)
    if not assignment:
        raise HTTPException(403, '流水未分派给你或已处理')
    final=(assignment[2].get('delivery') or {}).get('final')
    if final and final['owner_id']!=str(manager_id):
        raise HTTPException(409,final['actor']+'已填写，请刷新')
    return receipt, assignment


@router.post('/{uid}/{image}/{line}/confirm')
def confirm_link(uid: UUID, image: UUID, line: int, data: Review, fingerprint: str, manager_id: UUID,
                 db=Depends(get_db), user=Depends(write)):
    receipt, (_, manager, row) = locked_assignment(db,user,uid,image,line,fingerprint,manager_id)
    if row['delivery'].get('thread_ref') and not row['delivery'].get('final') and not supervisor(user):
        raise HTTPException(409,'请先确认负责并填写核对说明')
    if refund_review(row) or not row.get('registered_link') or not row.get('target'):
        raise HTTPException(409,'当前关联已变化，请刷新')
    result = payments.review(db,user,receipt,image,line,row['target']['key'],data.version,action='review',
                             match_note=data.match_note,bind_payer=data.bind_payer)
    record_event(receipt,row,user,manager,'确认关联',result['target']['label'],manager_id=manager_id)
    commit_confirmation(db,receipt,image,line,user)
    return dict(saved=True,binding_warning=result.get('binding_warning'))


@router.post('/{uid}/{image}/{line}/finish')
def finish(uid: UUID, image: UUID, line: int, data: Note, manager_id: UUID,
           db=Depends(get_db), user=Depends(write)):
    if manager_id!=user.id and not supervisor(user):
        raise HTTPException(403,'请由最终负责人在自己的核对列表填写')
    if not data.text.strip():
        raise HTTPException(422,'请填写最终核对说明')
    receipt, (_, manager, row) = locked_assignment(db,user,uid,image,line,data.fingerprint,manager_id)
    if row['delivery'].get('final'):
        raise HTTPException(409,'该流水已填写，请刷新')
    record_event(receipt,row,user,manager,'确认负责并填写',data.text.strip())
    entries=list(receipt.results[payments.KEY])
    i=next(i for i,r in enumerate(entries) if r['image']==str(image) and r['line']==line)
    delivery=entries[i]['delivery']
    event=delivery['events'][-1]
    final=dict(owner_id=str(manager_id),owner=manager,actor_id=event['actor_id'],
               actor=event['actor'],at=event['at'],text=event['result'])
    entries[i]=dict(entries[i],delivery=dict(delivery,final=final))
    links=receipt.results.get('_incoming_threads') or {}
    if delivery.get('thread_ref'):
        links={key:(dict(item,final={'actor':final['actor'],'at':final['at']})
                    if item.get('client_id')==delivery['thread_ref'] else item) for key,item in links.items()}
    receipt.results={**receipt.results,payments.KEY:entries,**({'_incoming_threads':links} if links else {})}
    commit_image(db,receipt,image)
    return final


@router.post('/{uid}/{image}/{line}/reply')
def reply(uid: UUID, image: UUID, line: int, data: Note, manager_id: UUID,
          db=Depends(get_db), user=Depends(write)):
    if not data.text.strip():
        raise HTTPException(422,'请填写核对说明')
    receipt, (_, manager, row) = locked_assignment(db,user,uid,image,line,data.fingerprint,manager_id)
    record_event(receipt,row,user,manager,'核对说明',data.text.strip())
    commit_and_publish(db,[],[row])
    return dict(saved=True)


@router.post('/{uid}/{image}/{line}/designate')
def designate(uid: UUID, image: UUID, line: int, data: Note, db=Depends(get_db), user=Depends(write)):
    if not can_manage_hr(db,user):
        raise HTTPException(403,'仅行政与财务部可指定客户')
    receipt = locked_receipt(db,uid)
    rows = [dict(r) for r in display_rows(db) if r['receipt']==str(uid)
            and r['image']==str(image) and r['line']==line and identity(r)==data.fingerprint]
    payments.show_duplicate_payments(rows,payments.records(db))
    if not rows or not pending(rows[0]) or ((rows[0].get('delivery') or {}).get('client') and not masked_payer(rows[0])):
        raise HTTPException(409,'流水已变化或已通知，请刷新')
    row = rows[0]
    if recipients(db,rows).get(route_key(row),(None,{}))[0]:
        raise HTTPException(409,'已有归属客户，请核实该客户的主负责人')
    directory = payments.client_directory(db)
    ids = directory.get(payments.client_key(data.text.strip()),[])
    if len(ids)!=1:
        raise HTTPException(422,'请输入唯一的客户全称')
    assigned = dict(designated_client=str(ids[0]), designated_token=identity(row),
                    designated_by=str(user.id), designated_at=now().isoformat())
    row.update(assigned)
    _, people = recipients(db,rows).get(route_key(row),(None,{}))
    if not people:
        raise HTTPException(422,'该客户没有可接收的客户主负责人')
    entries = [dict(r,**assigned) if r['image']==str(image) and r['line']==line else r
               for r in receipt.results[payments.KEY]]
    receipt.results = {**receipt.results,payments.KEY:entries}
    commit_image(db,receipt,image,actor=user)
    return dict(managers=people)


class LegacyNote(Note):
    project_month: str = Field(pattern=r'^[1-9][0-9]{3}-(0[1-9]|1[0-2])$')


@router.post('/{uid}/{image}/{line}/legacy')
def confirm_legacy(uid: UUID, image: UUID, line: int, data: LegacyNote, manager_id: UUID,
                   db=Depends(get_db), user=Depends(write)):
    note = data.text.strip()
    if not note:
        raise HTTPException(422, '请填写旧项目核实说明')
    note = f'{data.project_month[:4]}年{int(data.project_month[5:])}月的项目款 · {note}'
    receipt, (_, manager, row) = locked_assignment(db, user, uid, image, line, data.fingerprint, manager_id)
    if row['delivery'].get('thread_ref') and not row['delivery'].get('final') and not supervisor(user):
        raise HTTPException(409,'请先确认负责并填写核对说明')
    if _summary_status(row) != '客户无项目':
        raise HTTPException(409, '仅可对客户无项目的流水登记旧项目，请刷新后核实')
    record_event(receipt, row, user, manager, '新系统以前的项目', note, manager_id=manager_id)
    entries = list(receipt.results[payments.KEY])
    index = next(i for i, r in enumerate(entries) if r['image'] == str(image) and r['line'] == line)
    event = entries[index]['delivery']['events'][-1]
    entries[index] = dict(entries[index], legacy_project=note, legacy_project_month=data.project_month, reason='', no_projects=False,
                          match_details=['客户名：已人工核实', '人工确认为新系统以前的项目'],
                          resolution=event['action'], reviewed_at=event['at'],
                          reviewer=event['actor'], reviewer_id=event['actor_id'])
    receipt.results = {**receipt.results, payments.KEY: entries}
    commit_image(db, receipt, image)
    return dict(status=event['action'])


def match_assigned(db, user, receipt, assignment, image, line, data):
    row = assignment[2]
    if refund_review(row):
        raise HTTPException(409,REFUND_HINT+'，无需再次匹配')
    candidate = data.candidate_client
    if not candidate and row['delivery'].get('thread_ref') and not row['delivery'].get('final') and not supervisor(user):
        raise HTTPException(409,'请先确认负责并填写核对说明')
    if data.action == 'options' and not (data.candidate_page and data.candidate_page.offset):
        record_event(receipt, row, user, assignment[1], '进入人工匹配')
    values = data.model_dump()
    directory = payments.client_directory(db)
    client = row['delivery']['client']
    if candidate:
        if row.get('payer_review'):
            raise HTTPException(409,'请先对照原图核实户名')
        from incoming_comparisons import read_details
        from incoming_thread_ranking import primary_lookup
        from incoming_bindings import customer
        page = values.get('candidate_page') or {}
        key = page.get('unit') if data.action=='options' else data.choice
        if not key:
            raise HTTPException(409,'请从核对明细重新选择项目')
        for mode in ('saved','current'):
            details = read_details(db,user,receipt,row,mode=mode)
            groups = ('proof_clock',) if data.proof_clock and data.registration_only else ('exact','near','payments','projects')
            unit = next((item for group in groups
                         for item in details.get(group,[]) if item.get('key')==key and str(item.get('client'))==str(candidate)),None)
            if unit:
                break
        if not unit:
            raise HTTPException(409,'候选已变化，请刷新核对明细')
        client = customer(unit)
        if client not in directory.full_names or str(payments.client_root(directory,client))!=str(candidate):
            raise HTTPException(409,'客户归属发生变化，请刷新')
        def responsible(target):
            owners = {str(p['id']):p.get('name') for p in primary_lookup(db,[target])(target)}
            if not owners:
                raise HTTPException(409,'项目未设置客户主负责人，请联系行政与财务部核实')
            for uid in (str(user.id),str(assignment[0])):
                if uid in owners:
                    return uid,owners[uid]
            if supervisor(user):
                return next(iter(owners.items()))
            raise HTTPException(403,'请转交该客户的主负责人确认关联')
        owner,manager = responsible(unit)
        if not data.registration_only and any(p.get('key')==key and p.get('payment_id')
                                              for p in details.get('payments',[])):
            raise HTTPException(409,'已有同额付款登记，请直接关联该付款，避免重复入账')
        if data.registration_only:
            values.update(match_name='',registration_client=client)
        else:
            values.update(match_name=directory.full_names[client])
            if [str(uid) for uid in payments.payer_ids(directory,values['match_name'])]!=[client]:
                raise HTTPException(409,'客户全称存在歧义，请联系财务核实')
    elif data.registration_only or row.get('registered_link') or (row.get('reason') == ROUND_REVIEW and not data.match_name):
        if not client or (row.get('target') and not payments.unit_matches_client(directory, client, row['target'])):
            raise HTTPException(409,'请由行政与财务部核实原付款登记的客户归属')
        # 只能改关联已有实收，不能借此重新登记收款。
        values['match_name'] = ''
        values['registration_client'] = client
    else:
        values['match_name'] = row.get('assigned_client') or row.get('match_name') or row.get('payer')
        ids = payments.payer_ids(directory,values['match_name'] or '')
        if len(ids)!=1 or str(ids[0])!=client:
            raise HTTPException(409,'请由行政与财务部核实客户归属后再匹配')
    try:
        with db.begin_nested():
            result = payments.review(db, user, receipt, image, line, **values)
            if candidate:
                targets = result['options'] if data.action=='options' else [result['target']]
                for target in targets:
                    if (target['key']!=key or str(target.get('client'))!=str(candidate)
                            or customer(target)!=client or responsible(target)[0]!=owner):
                        raise HTTPException(409,'项目或负责人已变化，请重新选择')
                if data.action=='options':
                    result = dict(options=targets,candidate_page=result.get('candidate_page'),owner_name=manager,
                                registration_mode=data.registration_only)
    except HTTPException as exc:
        record_event(receipt, row, user, assignment[1], '匹配未完成', str(exc.detail))
        commit_and_publish(db, [], [row])
        raise
    if data.action == 'options':
        commit_and_publish(db, [], [row])
        return result
    if candidate or identity(result) != identity(row):
        entries = list(receipt.results[payments.KEY])
        i = entries.index(result)
        delivery = dict(row['delivery'],fingerprint=identity(result))
        if candidate:
            if delivery.get('final'):
                delivery['prior_finals'] = [*delivery.get('prior_finals',[]), delivery.pop('final')]
            delivery.update(client=client,client_name=directory.full_names[client],
                            managers={**delivery['managers'],owner:manager})
        entries[i] = dict(result,delivery=delivery)
        receipt.results = {**receipt.results,payments.KEY:entries}
    record_event(receipt,row,user,manager if candidate else assignment[1],
                 '确认关联' if candidate else '匹配成功',result['target']['label'],manager_id=owner if candidate else assignment[0])
    commit_confirmation(db,receipt,image,line,user)
    return dict(target=result['target'],binding_warning=result.get('binding_warning'))
