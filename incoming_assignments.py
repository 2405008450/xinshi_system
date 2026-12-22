"""按截图、客户经理合并进账待核通知。分派与流水同事务保存。"""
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
    return supervisor(user) or managers(db).filter(AppUser.id == user.id).first() is not None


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


def pending(row):
    from icbc_matching import PENDING
    return (not any(row.get(k) for k in ('duplicate_of','duplicate_payment','archived_override',
                                         'recheck_conflict','payer_review','excluded','legacy_project'))
            and (_summary_status(row) in ('需人工核对', PENDING, '未匹配结算单元', '客户无项目')
                 or kind(row) == '仅金额匹配'))


def identity(row):
    if row.get('fingerprint'):
        return row['fingerprint']
    return str(uuid5(NAMESPACE_URL, repr(tuple(row.get(k) for k in
        ('image','line','payer','at','amount','possible_income','processed_at','edited_at','reason')))))


def route_key(row):
    return row['image'], row['line'], identity(row)


def display_rows(db):
    from finance_payment_screenshots import _legacy_remarks
    rows = [dict(r) for r in payments.incoming_display_rows(db)]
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


def recipients(db, rows):
    if not rows:
        return {}
    directory = payments.client_directory(db)
    owners = {}
    participants = {}
    wallet_cache = {'clients':directory}
    owner_rows = {}
    for row in rows:
        row.pop('manager_reason', None)
        row.pop('assigned_client', None)
        name = row.get('match_name') or row.get('payer') or ''
        ids = payments.payer_ids(directory, name)
        delivery = row.get('delivery') or {}
        if delivery.get('thread_owners') and delivery.get('fingerprint')==identity(row):
            participants[route_key(row)] = delivery['thread_owners']
        uid = ids[0] if len(ids)==1 else None
        ambiguous = len(ids)>1
        target = row.get('target') or {}
        # 代付户名可能属于其他客户。关联登记按项目归属通知，保留已确定的子客户。
        if row.get('registered_link') and target.get('client'):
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
            if '*' in name:
                from icbc_matching import masked_clients
                candidates.update(masked_clients(db,row,wallet_cache))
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
    if not owners and not participants:
        return {}
    states = responsibility_states(db, {root for root, _ in owners.values()})[0] if owners else {}
    people = {str(p.id): p.full_name or p.username for p in managers(db)}
    result = {}
    for key, (root, uid) in owners.items():
        primary = states.get(('sub_client', str(uid)), {}).get('primaries') if uid != root else None
        if not primary and str(uid) in directory.parents:
            primary = states.get(('sub_client', directory.parents[str(uid)]), {}).get('primaries')
        primary = primary or states.get(('client', str(root)), {}).get('primaries', [])
        result[key] = (str(uid), {m['id']: people[m['id']] for m in primary if m.get('id') in people})
        if not result[key][1]:
            owner_rows[key]['manager_reason'] = '客户主负责人无法接收通知' if primary else '客户未设置主负责人'
    for key, invited in participants.items():
        uid, assigned = result.get(key,(None,{}))
        result[key] = (uid, {**assigned, **{i:people[i] for i in invited if i in people}})
    return result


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
        row.update(can_designate=not uid and not delivery.get('client') and (not matched or ambiguous),
                   registration_review=registration_review(row), review_kind=kind(row), assignable=pending(row), assignment_token=identity(row),
                   primary_managers=people, notified=bool(delivery.get('sent_at') and people
                   and delivery.get('client')==uid and delivery.get('fingerprint')==identity(row)
                   and people.keys() <= delivery.get('managers',{}).keys()))
        if not saved_only and row.get('recheck_conflict') and not row.get('conflict_originals'):
            old = originals[row['receipt'],row['image']]
            row['conflict_originals'] = [payments.conflict_snapshot(r) for r in
                payments.conflict_candidates(row,old,row['account'])]


def notice_id(image, owner, recipient):
    return uuid5(NAMESPACE_URL, f'incoming-review/{image}/{owner}/{recipient}')


def commit_image(db, receipt, image, *, remind_line=None, actor=None, only_line=None):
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
    pushes = dispatch_image(db, receipt, str(image), rows, routing, remind_line, only_line=only_line)
    commit_and_publish(db, pushes, rows)


def dispatch_image(db, receipt, image, rows, routing, remind_line=None, *, only_line=None):
    """在流水锁内合并通知，已有截图再次提取不重复提醒。"""
    entries = list(receipt.results.get(payments.KEY, []))
    selected = {row['line']: row for row in rows}
    groups = defaultdict(list)
    changed = set()
    moment = now()
    for i, entry in enumerate(entries):
        if entry['image'] != image:
            continue
        if only_line is not None and entry['line'] != only_line:
            # 同图通知按人汇总。其他行只读上次保存的接收人，不重新匹配、分配或提醒。
            saved = entry.get('delivery') or {}
            if saved.get('fingerprint') == identity(entry) and pending(dict(entry,account=receipt.account)):
                for owner in saved.get('managers',{}):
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
        if old.get('fingerprint') != identity(row) or (old.get('client') != uid and not (old.get('thread_ref') and not old.get('client'))):
            old = {}
        entry['delivery'] = dict(**{k:old[k] for k in ('thread_owners','thread_ref','final') if k in old},
                                 client=uid, client_name=row.get('assigned_client'), status=kind(row), fingerprint=identity(row), managers=people,
                                 manager_reason=row.get('manager_reason') if not people else None,
                                 events=old.get('events', []), notes=old.get('notes', []), sent_at=old.get('sent_at') or
                                 (moment.isoformat() if people else None))
        for owner in people:
            if old.get('final') and owner!=old['final']['owner_id']:
                continue
            groups[owner].append(entry)
            if (owner not in old.get('managers', {}) or row['line'] == remind_line
                    or old.get('status','未匹配结算单元') != kind(row)):
                changed.add(owner)
    receipt.results = {**receipt.results, payments.KEY: entries}
    pushes = []
    notices = {n.id:n for n in db.query(AppNotification).filter_by(
        notification_type='incoming_review', related_entity_id=UUID(image)).with_for_update()}
    active = set()
    if groups:
        boss = db.query(AppUser).filter_by(username='williamzhao', is_active=True, is_deleted=False).first()
        for owner, items in groups.items():
            name = items[0]['delivery']['managers'][owner]
            counts = [f'{count} 笔{status}' for status in dict.fromkeys(i['delivery'].get('status','待核实') for i in items)
                      if (count := sum(item['delivery'].get('status','待核实') == status for item in items))]
            detail = '、'.join(counts)
            for recipient in {owner, *([str(boss.id)] if boss else [])}:
                key = notice_id(image, owner, recipient)
                active.add(key)
                notice = notices.get(key)
                if notice is None:
                    notice = AppNotification(id=key, recipient_user_id=UUID(recipient),
                                             related_entity_id=UUID(image), notification_type='incoming_review')
                    db.add(notice)
                notice.title = f'进账核对 · {name} · {BANKS[receipt.account]}'
                notice.content = f'截图 {image[:8]} · {detail}，请核实。'
                if remind_line is not None:
                    notice.content += '行政部已补充说明。'
                if owner in changed or not notice.created_at:
                    notice.created_at = moment.replace(tzinfo=None)
                    notice.is_read = False
                    notice.read_at = None
                    pushes.append((UUID(recipient), NotificationResponse.model_validate(notice).model_dump(mode='json')))
    for key, notice in notices.items():
        if key not in active:
            notice.content = f'截图 {image[:8]} · 当前已无待核流水。'
    return pushes


def commit_and_publish(db, pushes, rows):
    # 只通知相关会话重新查询。流水、匹配结果和说明仍由接口逐笔鉴权。
    recipients = {UUID(uid) for row in rows for uid in (row.get('delivery') or {}).get('managers', {})}
    recipients.update(uid for uid, _ in pushes)
    if rows or pushes:
        recipients.update(uid for uid, in db.query(AppUser.id).filter(
            AppUser.is_active.is_(True), AppUser.is_deleted.is_(False),
            AppUser.username.in_(SUPERVISORS) |
            department_condition(db, ['行政部','行政部门'])))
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


def authorized_rows(db, user, rows, *, include_matched=False):
    boss = supervisor(user)
    if not boss and not can_receive(db, user):
        raise HTTPException(403, '仅指定客户经理可查看待核流水')
    rows = [r for r in rows if (pending(r) or (include_matched and (r.get('target') or r.get('legacy_project')) and not r.get('excluded')))
            and r.get('delivery') and
            (boss or str(user.id) in r['delivery']['managers'])]
    routing = recipients(db, rows)
    for r in rows:
        delivery = r['delivery']
        uid, people = routing.get(route_key(r), (None, {}))
        if uid != delivery['client'] or delivery['fingerprint'] != identity(r):
            continue
        for owner in people.keys() & delivery['managers'].keys():
            if boss or owner == str(user.id):
                yield owner, people[owner], r


@router.post('/dispatch')
def dispatch_pending(db=Depends(get_db), user=Depends(write)):
    # 对已有的待核流水补发。按实时客户归属校验，和截图导入使用同一把事务锁。
    if not can_manage_hr(db,user):
        raise HTTPException(403, '仅行政部可分派进账')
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
    for (uid,image), items in grouped.items():
        if not any(not r.get('delivery') or
                   r['delivery'].get('status','未匹配结算单元') != kind(r) or
                   (r['delivery'].get('client'),r['delivery']['managers']) != routing.get(route_key(r), (None,{}))
                   for r in items):
            continue
        receipt = db.query(Receipt).filter_by(id=UUID(uid)).with_for_update().first()
        updated += 1
        affected.extend(items)
        pushes.extend(dispatch_image(db,receipt,image,items,routing))
    commit_and_publish(db,pushes,affected)
    return dict(sent=len(pushes), updated=updated)


def _result_fields(row):
    # 与行政部共用结果展示，只投影核对依据，不下发其他客户候选、签名、原图或通知名单。
    fields = ('payer','amount','currency','at','date_only','reason','resolution','stage','mid_no',
              'mask_priority','masked_payer','matched_client','amount_only','registration_checked',
              'match_details','amount_comparison','difference_reason','recognition_issue',
              'sub_client_review','shop_payment_amount','shop_actual_amount','icbc_detail_amount',
              'icbc_transaction_amount','reviewer','reviewed_at','processed_at','match_note','duplicate_detected_at')
    result = {k:row[k] for k in fields if k in row}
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
            db,user,[dict(entry,receipt=str(uid),account=receipt.account)],include_matched=True)):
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
               db=Depends(get_db),user=Depends(read)):
    from incoming_comparisons import read_details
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
                authorized_rows(db,user,[row],include_matched=True)):
            raise HTTPException(403,'无权查看该笔通知')
    if version != (row.get('comparison_ref') or row.get('processed_at') or ''):
        raise HTTPException(409,'核对结果已更新，请刷新后查看')
    return read_details(db,user,receipt,row,assigned=not admin and not supervisor(user))


@router.get('')
def inbox(db=Depends(get_db), user=Depends(read)):
    if not can_receive(db, user):
        raise HTTPException(403, '仅指定客户经理可查看待核流水')
    rows = [dict(r) for r in display_rows(db) if r.get('delivery')]
    payments.show_duplicate_payments(rows, payments.records(db))
    items, matched = [], []
    for owner, name, row in authorized_rows(db, user, rows, include_matched=True):
        item = {k: row.get(k) for k in ('account','receipt','image','line','payer','amount','currency','at',
                                        'fingerprint','reviewed_at','edited_at','reason')}
        item.update(status=kind(row), registration_review=registration_review(row), assignment_token=identity(row), assigned_client=row.get('assigned_client'),
                    possible_income=row.get('possible_income') or row.get('unverified_amount'), manager_id=owner, manager=name, bank=BANKS[row['account']],
                    notice_id=str(notice_id(row['image'], owner, user.id)))
        final = row['delivery'].get('final')
        item.update(final=final,thread_ref=row['delivery'].get('thread_ref'),own_assignment=owner==str(user.id))
        if final and pending(row) and owner!=final['owner_id']:
            matched.append(dict(item,reviewer=final['actor'],label='已填写，待核对入账',filled_only=True,
                                match_note=final['text'],matched_at=final['at']))
            continue
        item['replies'] = [e for e in row['delivery']['events'] if e['action']=='核对说明']
        if row.get('legacy_project'):
            matched.append(dict(item, reviewer=row['reviewer'], label='新系统以前的项目',
                                match_note=row['legacy_project'], matched_at=row['reviewed_at']))
            continue
        if row.get('target') and not pending(row):
            matched.append(dict(item, reviewer=row.get('reviewer') or '系统',
                                label=row['target'].get('label'), stage=row.get('stage'),
                                match_note=row.get('match_note'), matched_at=row.get('reviewed_at') or row.get('processed_at')))
            continue
        item.update(_result_fields(row),match_status=_summary_status(row),review_kind=kind(row),
                    comparison_ref=row.get('comparison_ref'),history=[_result_fields(h) for h in row.get('history',[])])
        if row.get('target'):
            item['current_label'] = row['target'].get('label')
        items.append(dict(item,
                          acknowledged=any(e['action']=='确认收到' and e['actor_id']==owner and
                                           (not row['delivery']['notes'] or e['at']>=row['delivery']['notes'][-1]['at'])
                                           for e in row['delivery']['events']),
                          notes=row['delivery']['notes'], sent_at=row['delivery']['sent_at']))
    return dict(supervisor=supervisor(user), items=sorted(items, key=lambda r:r['sent_at'], reverse=True),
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


@router.post('/{uid}/{image}/{line}/notes')
def annotate(uid: UUID, image: UUID, line: int, data: Note, db=Depends(get_db), user=Depends(write)):
    if not can_manage_hr(db, user):
        raise HTTPException(403, '仅行政部可补充说明')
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
    if not row.get('registered_link') or not row.get('target'):
        raise HTTPException(409,'当前关联已变化，请刷新')
    result = payments.review(db,user,receipt,image,line,row['target']['key'],data.version,action='review',
                             match_note=data.match_note)
    record_event(receipt,row,user,manager,'确认关联',result['target']['label'],manager_id=manager_id)
    commit_image(db,receipt,image)
    return dict(saved=True)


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
        raise HTTPException(403,'仅行政部可指定客户')
    receipt = locked_receipt(db,uid)
    rows = [dict(r) for r in display_rows(db) if r['receipt']==str(uid)
            and r['image']==str(image) and r['line']==line and identity(r)==data.fingerprint]
    payments.show_duplicate_payments(rows,payments.records(db))
    if not rows or not pending(rows[0]) or (rows[0].get('delivery') or {}).get('client'):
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


@router.post('/{uid}/{image}/{line}/legacy')
def confirm_legacy(uid: UUID, image: UUID, line: int, data: Note, manager_id: UUID,
                   db=Depends(get_db), user=Depends(write)):
    note = data.text.strip()
    if not note:
        raise HTTPException(422, '请填写旧项目核实说明')
    receipt, (_, manager, row) = locked_assignment(db, user, uid, image, line, data.fingerprint, manager_id)
    if row['delivery'].get('thread_ref') and not row['delivery'].get('final') and not supervisor(user):
        raise HTTPException(409,'请先确认负责并填写核对说明')
    if _summary_status(row) != '客户无项目':
        raise HTTPException(409, '仅可对客户无项目的流水登记旧项目，请刷新后核实')
    record_event(receipt, row, user, manager, '新系统以前的项目', note, manager_id=manager_id)
    entries = list(receipt.results[payments.KEY])
    index = next(i for i, r in enumerate(entries) if r['image'] == str(image) and r['line'] == line)
    event = entries[index]['delivery']['events'][-1]
    entries[index] = dict(entries[index], legacy_project=note, reason='', no_projects=False,
                          match_details=['客户名：已人工核实', '人工确认为新系统以前的项目'],
                          resolution=event['action'], reviewed_at=event['at'],
                          reviewer=event['actor'], reviewer_id=event['actor_id'])
    receipt.results = {**receipt.results, payments.KEY: entries}
    commit_image(db, receipt, image)
    return dict(status=event['action'])


def match_assigned(db, user, receipt, assignment, image, line, data):
    row = assignment[2]
    if row['delivery'].get('thread_ref') and not row['delivery'].get('final') and not supervisor(user):
        raise HTTPException(409,'请先确认负责并填写核对说明')
    if data.action == 'options' and not (data.candidate_page and data.candidate_page.offset):
        record_event(receipt, row, user, assignment[1], '进入人工匹配')
    values = data.model_dump()
    directory = payments.client_directory(db)
    client = row['delivery']['client']
    if data.registration_only or row.get('registered_link') or (row.get('reason') == ROUND_REVIEW and not data.match_name):
        if not client or (row.get('target') and not payments.unit_matches_client(directory, client, row['target'])):
            raise HTTPException(409,'请由行政部核实原付款登记的客户归属')
        # 只能改关联已有实收，不能借此重新登记收款。
        values['match_name'] = ''
        values['registration_client'] = client
    else:
        values['match_name'] = row.get('assigned_client') or row.get('match_name') or row.get('payer')
        ids = payments.payer_ids(directory,values['match_name'] or '')
        if len(ids)!=1 or str(ids[0])!=client:
            raise HTTPException(409,'请由行政部核实客户归属后再匹配')
    try:
        with db.begin_nested():
            result = payments.review(db, user, receipt, image, line, **values)
    except HTTPException as exc:
        record_event(receipt, row, user, assignment[1], '匹配未完成', str(exc.detail))
        commit_and_publish(db, [], [row])
        raise
    if data.action == 'options':
        commit_and_publish(db, [], [row])
        return result
    if identity(result) != identity(row):
        entries = list(receipt.results[payments.KEY])
        i = entries.index(result)
        entries[i] = dict(result,delivery=dict(row['delivery'],fingerprint=identity(result)))
        receipt.results = {**receipt.results,payments.KEY:entries}
    record_event(receipt, row, user, assignment[1], '匹配成功', result['target']['label'], manager_id=assignment[0])
    commit_image(db, receipt, image)
    return dict(target=result['target'])
