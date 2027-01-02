"""内部财务群的流水讨论。群消息和 @ 通知沿用原讨论服务，凭证只保存首条消息的关联。"""
from department_utils import ADMIN_DEPARTMENT_NAMES
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from database import get_db
from models import AppUser, AppNotification
from chat_time import api_time, now
from incoming_assignments import recipients,route_key,display_rows,masked_payer,refund_review,REFUND_HINT
from notification_ws import broadcast_to_users
from discussion_chat_models import DiscussionMessage, DiscussionMember, DiscussionMention
import discussion_chat_service as chat
import discussion_mentions
import editor_screenshot_service as screenshots
from organization_service import department_condition
from routers.discussion_chat import MessageCreate, actor
from incoming_assignments import (Receipt, payments, write, pending, can_manage_hr, managers,
    locked_receipt, identity, kind, prepare_amounts, responsibility_states, BANKS, authorized_rows, DISCUSS, record_event)

router = APIRouter(prefix='/incoming-threads',tags=['进账子会话'])
ROOM = '内部财务群'
REPLY_MENTION = 'incoming_thread_chat_mention'
KEY = '_incoming_threads'


def finance_room(db,user,room_id=None):
    if room_id is None:
        rooms = [r for r in chat.room_specs(db) if r['name'].strip()==ROOM]
        if len(rooms)!=1:
            raise HTTPException(409,'未找到唯一的内部财务群，请核实会话名称')
        room_id = UUID(rooms[0]['id'])
    room = chat.require_room(db,user,room_id)
    if room['name'].strip()!=ROOM:
        raise HTTPException(403,'仅限内部财务群')
    return room_id


def assigned_room(db,user,*,join=False):
    """仅经本人待核任务鉴权后调用；只允许进入唯一的内部财务群。"""
    rooms=[r for r in chat.room_specs(db) if r['name'].strip()==ROOM]
    if len(rooms)!=1:
        raise HTTPException(409,'未找到唯一的内部财务群，请核实会话名称')
    spec=rooms[0]
    room=UUID(spec['id'])
    if not chat.can_view_room(db,user,spec) or not discussion_mentions.eligible_users(db,spec,{user.id}):
        raise HTTPException(403,'没有内部财务群会话权限')
    member=bool(db.query(DiscussionMember).filter_by(room_id=room,user_id=user.id).first())
    if join and not member:
        last=db.query(DiscussionMessage.id).filter_by(room_id=room).order_by(DiscussionMessage.id.desc()).first()
        discussion_mentions.join_members(db,room,[user.id],last[0] if last else 0)
    return room,member


def primary_users(db,room_id,user):
    states,_,_ = responsibility_states(db)
    ids = {str(p['id']) for state in states.values() for p in state['primaries'] if p.get('id')}
    members = {uid for uid, in db.query(DiscussionMember.user_id).filter_by(room_id=room_id)}
    return [dict(id=str(p.id),name=p.full_name or p.username,member=p.id in members)
            for p in managers(db).order_by(AppUser.username) if str(p.id) in ids and p.id!=user.id]


def audience(db,room,user):
    members = {uid for uid, in db.query(DiscussionMember.user_id).filter_by(room_id=room)}
    admins = db.query(AppUser).filter(AppUser.is_active.is_(True),AppUser.is_deleted.is_(False),
                                     department_condition(db,ADMIN_DEPARTMENT_NAMES))
    def people(query):
        return [dict(id=str(p.id),name=p.full_name or p.username,member=p.id in members)
                for p in query.order_by(AppUser.username) if p.id!=user.id]
    return people(managers(db)),people(admins)


def numbered_rows(results):
    return payments.numbered_entries(results.get(payments.KEY, []),results.get('_replaced'))


def source_line(row):
    number = row.get('source_line') or (row.get('boc_evidence') or {}).get('time_line') or row.get('line')
    return number if isinstance(number,int) and number>0 else None


def current(db,user,uid,image,line,token,assigned=False):
    if not assigned and not can_manage_hr(db,user):
        raise HTTPException(403,'仅行政与财务部可从进账流水发起讨论')
    rows = [dict(r) for r in display_rows(db) if r['receipt']==str(uid)
            and r['image']==str(image) and r['line']==line and identity(r)==token]
    payments.show_duplicate_payments(rows,payments.records(db))
    if assigned:
        if not any(owner==str(user.id) for owner,_,_ in authorized_rows(db,user,rows)):
            raise HTTPException(403,'只能从本人待核流水发起讨论')
        if (rows[0].get('delivery') or {}).get('final'):
            raise HTTPException(409,'该流水已确认负责人，请刷新')
    else:
        prepare_amounts(db,rows,user)
    if not rows or not pending(rows[0]):
        raise HTTPException(409,'该流水已变化或不属于可通知范围，请刷新')
    return rows[0]


def attach_participants(db,receipt,row,owners,ref):
    entries = list(receipt.results[payments.KEY])
    i = next(i for i,r in enumerate(entries) if r['image']==row['image'] and r['line']==row['line'])
    old=entries[i].get('delivery') or {}
    if old.get('fingerprint')!=identity(row):
        old={}
    additions={str(p.id):p.full_name or p.username for p in managers(db).filter(AppUser.id.in_(owners))}
    if not additions or old.get('final'):
        return set()
    client,people=recipients(db,[row]).get(route_key(row),(None,{}))
    invited=sorted(set(old.get('thread_owners',[]))|additions.keys())
    delivery=dict(old,client=client,status=kind(row),fingerprint=identity(row),
                  managers={**people,**additions},thread_owners=invited,thread_ref=str(ref),
                  events=old.get('events',[]),notes=old.get('notes',[]),sent_at=old.get('sent_at') or now().isoformat())
    entries[i]=dict(entries[i],delivery=delivery)
    receipt.results={**receipt.results,payments.KEY:entries}
    return {UUID(i) for i in delivery['managers']}


def thread_key(uid, row, results=None):
    # 同图中不同的交易行可以同名、同秒、同额，流水指纹不能单独标识子会话。
    prefix = '/'.join([str(uid), row['image'], identity(row)])
    key = f"{prefix}/{row['line']}"
    links = (results or {}).get(KEY) or {}
    if key in links or prefix not in links:
        return key
    # 老记录未带行号。仅在能够唯一确认原行时沿用旧键，不把旧留言复制给另一行。
    old = links[prefix]
    candidates = [r for r in results.get(payments.KEY, [])
                  if r['image'] == row['image'] and identity(r) == identity(row)]
    if old.get('source_line'):
        candidates = [r for r in candidates if source_line(r) == old['source_line']]
    if len(candidates) > 1:
        candidates = [r for r in candidates if (r.get('delivery') or {}).get('thread_ref') == old['client_id']]
    return prefix if len(candidates) == 1 and candidates[0]['line'] == row['line'] else key


def candidate_names(db,receipt,row):
    if not masked_payer(row):
        return []
    from icbc_matching import masked_name_clients
    snapshot=(receipt.results.get('_comparison_details') or {}).get(f"{row['image']}:{row['line']}") or {}
    names = (snapshot.get('details') or {}).get('names') if snapshot.get('ref')==row.get('comparison_ref') else None
    if not names:
        names=masked_name_clients(db,payments.clean(row['payer']),{})
    return list(dict.fromkeys(n for n in names.values() if n))


@router.get('/options')
def options(uid:UUID,image:UUID,line:int,token:str,db=Depends(get_db),user=Depends(write),assigned:bool=False):
    row = current(db,user,uid,image,line,token,assigned)
    room,member=assigned_room(db,user) if assigned else (finance_room(db,user),True)
    receipt = db.get(Receipt,uid)
    existing = (receipt.results.get(KEY) or {}).get(thread_key(uid,row,receipt.results))
    delivery = row.get('delivery') or {}
    if existing and delivery.get('thread_scope')=='top3' and (root:=root_message(db,room,existing)):
        staff,admins=audience(db,room,user)
        auto=set(delivery.get('auto_owners',[]))
        return dict(room=str(room),existing_message=str(root.id),people=staff,
                    all_staff=[p for p in staff if p['id'] not in auto],
                    auto_names=[p['name'] for p in staff if p['id'] in auto],
                    administration=admins,suggested=[],join_self=not member,
                    candidate_names=candidate_names(db,receipt,row) if masked_payer(row) else None)
    if assigned:
        staff,admins=audience(db,room,user)
        return dict(room=str(room),people=staff,all_staff=staff,administration=admins,suggested=[],join_self=not member,
                    candidate_names=candidate_names(db,receipt,row) if masked_payer(row) else None)
    if existing:
        root = root_message(db,room,existing)
        if root:
            return dict(room=str(room),message=str(root.id))
    if masked_payer(row):
        staff,admins=audience(db,room,user)
        return dict(room=str(room),people=primary_users(db,room,user),all_staff=staff,administration=admins,
                    suggested=[],candidate_names=candidate_names(db,receipt,row))
    directory = payments.client_directory(db)
    ids = set(row.get('amount_candidates') or [])
    for name in [row.get('match_name') or row.get('payer'),*[h['name'] for h in row.get('similar') or []]]:
        ids.update(str(i) for i in payments.payer_ids(directory,name or ''))
    if row.get('target'):
        ids.add(str(row['target'].get('client')))
    states,_,_ = responsibility_states(db,{UUID(str(payments.client_root(directory,UUID(i)))) for i in ids}) if ids else ({},None,None)
    suggested = set()
    for i in ids:
        record = states.get(('sub_client',i)) or states.get(('client',i))
        if not record or not record['primaries']:
            record = states.get(('client',str(payments.client_root(directory,UUID(i)))))
        suggested.update(str(p['id']) for p in (record or {}).get('primaries',[]))
    people = primary_users(db,room,user)
    staff,admins = audience(db,room,user)
    return dict(room=str(room),people=people,all_staff=staff,administration=admins,suggested=[p['id'] for p in people if p['id'] in suggested])


class Start(BaseModel):
    uid: UUID
    image: UUID
    line: int
    token: str
    room: UUID
    owners: list[UUID] = Field(default_factory=list,max_length=20)
    all_staff: bool = False
    text: str = Field(default='',max_length=1000)
    invite: bool = False
    notify: bool = True
    assigned: bool = False


class ThreadMessage(MessageCreate):
    # 仅内部使用，批量名单由服务端按部门生成。
    mentioned_user_ids: list[UUID]


def root_message(db,room,item):
    return db.query(DiscussionMessage).filter_by(room_id=room,client_message_id=UUID(item['client_id']),
        sender_id=UUID(item['sender']),recalled_at=None).first()


def refresh_thread_statuses(receipt,image,line):
    # 折叠时只读取子会话摘要，撤销、再次核对等操作也同步更新。
    from finance_payment_screenshots import _summary_status
    links=receipt.results.get(KEY)
    if not links:
        return
    updated={}
    for row in receipt.results.get(payments.KEY,[]):
        if row['image']!=str(image) or (line is not None and row['line']!=line):
            continue
        key=thread_key(receipt.id,row,receipt.results)
        if key in links:
            status=_summary_status(dict(row,account=receipt.account))
            if links[key].get('status')!=status:
                updated[key]=dict(links[key],status=status)
    if updated:
        receipt.results={**receipt.results,KEY:{**links,**updated}}


def announce_confirmation(db,receipt,row,user,people):
    """将结果作为原子会话内的 @ 回复保存，不创建新的铃铛。"""
    links=dict(receipt.results.get(KEY) or {})
    key=thread_key(receipt.id,row,receipt.results)
    ref=(row.get('delivery') or {}).get('thread_ref')
    previous=next((k for k,v in links.items() if ref and v['client_id']==ref),key)
    item=links.get(previous)
    if not item or (previous!=key and key in links):
        return set()
    room=UUID(item['room'])
    if not root_message(db,room,item):
        return set()
    members={uid for uid, in db.query(DiscussionMember.user_id).filter_by(room_id=room)}
    ids={UUID(uid) for uid in people} & members - {user.id}
    names={str(p.id):p.full_name or p.username for p in managers(db).filter(AppUser.id.in_(ids))} if ids else {}
    recipients=[uid for uid in people if uid in names]
    author=user.full_name or user.username
    target=row['target']
    text=''.join('@'+names[uid]+' ' for uid in recipients)+author+' 已确认关联 · 人工已核对'
    text+=' · '+(target.get('label') or target.get('orderNo') or '结算单元')
    message=dict(id=str(uuid4()),author=author,author_id=str(user.id),at=now().isoformat(),
                 text=text,recipients=recipients,reply_to=None)
    links.pop(previous)
    links[key]=dict(item,status='人工已核对',replies=[*item.get('replies',[]),message])
    receipt.results={**receipt.results,KEY:links}
    for notice in db.query(AppNotification).filter_by(notification_type='incoming_thread',
            related_entity_id=UUID(item['client_id'])).with_for_update():
        notice.content='该笔进账已由'+author+'确认关联 · 人工已核对。'
    return members & {UUID(uid) for uid in thread_participants(links[key])}


def invite_transferee(db,receipt,ref,user,person):
    links = dict(receipt.results.get(KEY) or {})
    key = next((k for k,v in links.items() if v['client_id']==ref),None)
    if not key:
        return
    item=links[key]
    room=finance_room(db,user,UUID(item['room']))
    if str(person.id) not in thread_participants(item):
        links[key]=dict(item,invited=[*item.get('invited',[]),str(person.id)])
        receipt.results={**receipt.results,KEY:links}
    if db.query(DiscussionMember).filter_by(room_id=room,user_id=person.id).first():
        return
    if not discussion_mentions.eligible_users(db,chat.require_room(db,user,room),{person.id}):
        raise HTTPException(409,'接收人没有内部财务群权限，无法接手该子会话')
    last=db.query(DiscussionMessage.id).filter_by(room_id=room).order_by(DiscussionMessage.id.desc()).first()
    discussion_mentions.join_members(db,room,[person.id],last[0] if last else 0)


@router.post('/start')
def start(data:Start,db=Depends(get_db),user=Depends(write)):
    receipt = locked_receipt(db,data.uid)
    row = current(db,user,data.uid,data.image,data.line,data.token,data.assigned)
    if data.assigned:
        room,member=assigned_room(db,user,join=data.invite)
        if room!=data.room or not (member or data.invite):
            raise HTTPException(409,'请确认加入内部财务群')
    room = finance_room(db,user,data.room)
    return _create_thread(db,user,room,receipt,row,data)


def start_automatic(db,user,uid,image,line,token,owners):
    """只处理本笔已通知的主负责人。重试时再次检查归属及会话是否已存在。"""
    if not owners or not can_manage_hr(db,user):
        return
    receipt=locked_receipt(db,uid)
    row=next((dict(r,account=receipt.account) for r in receipt.results.get(payments.KEY,[])
              if r['image']==str(image) and r['line']==line and identity(r)==token),None)
    delivery=(row or {}).get('delivery') or {}
    if (not row or (masked_payer(row) and delivery.get('thread_scope')!='top3') or not pending(row) or delivery.get('fingerprint')!=token
            or delivery.get('thread_ref') or delivery.get('final') or delivery.get('auto_owners')!=owners
            or not set(owners).issubset(delivery.get('managers',{}))):
        db.rollback()
        return
    room,_=assigned_room(db,user,join=True)
    everyone=delivery.get('thread_scope')=='all'
    data=Start(uid=uid,image=image,line=line,token=token,room=room,owners=[] if everyone else owners,all_staff=everyone,
               text=REFUND_HINT if refund_review(row) else '',notify=False,invite=True)
    result=_create_thread(db,user,room,receipt,row,data,automatic=True)
    db.commit()
    return result


def _create_thread(db,user,room,receipt,row,data,*,automatic=False):
    links = dict(receipt.results.get(KEY) or {})
    key = thread_key(data.uid,row,receipt.results)
    root=None
    if key in links:
        root = root_message(db,room,links[key])
        if root and (automatic or (not data.assigned and (row.get('delivery') or {}).get('thread_scope')!='top3')):
            return dict(room=str(room),message=str(root.id))
    staff,admins = audience(db,room,user)
    delivery=row.get('delivery') or {}
    excluded=set(delivery.get('auto_owners',[])) if root and delivery.get('thread_scope')=='top3' else set()
    people = {p['id']:p for p in (staff if automatic or data.all_staff or data.assigned or excluded else primary_users(db,room,user))}
    owners = [uid for uid in people if uid not in excluded] if data.all_staff else list(dict.fromkeys(map(str,data.owners)))
    if not owners or any(uid not in people for uid in owners):
        raise HTTPException(409,'客户主负责人已变化，请重新选择')
    selected = list(map(UUID,owners))
    missing = {UUID(p['id']) for p in admins if not p['member']} - set(selected)
    if not data.invite and (missing or any(not people[uid]['member'] for uid in owners)):
        raise HTTPException(409,'部分接收人或行政与财务部成员尚未入群，请先确认邀请')
    if missing:
        eligible = discussion_mentions.eligible_users(db,chat.require_room(db,user,room),missing)
        if len(eligible)!=len(missing):
            raise HTTPException(409,'部分行政与财务部成员没有会话权限，请核实')
        last = db.query(DiscussionMessage.id).filter_by(room_id=room).order_by(DiscussionMessage.id.desc()).first()
        discussion_mentions.join_members(db,room,sorted(missing),last[0] if last else 0)
    ref = root.client_message_id if root else uuid4()
    names = [people[uid]['name'] for uid in owners]
    number = row.get('transaction_no') or next((r.get('transaction_no') for r in numbered_rows(receipt.results)
        if r['image']==row['image'] and r['line']==row['line']),None)
    item = dict(client_id=str(ref),transaction_no=number,sender=str(user.id),room=str(room),owners=owners,names=names,source_line=source_line(row),
                payer=row.get('payer') or '户名待核实',at=row.get('at'),bank=BANKS[row['account']],
                amount=row.get('amount') or row.get('possible_income') or row.get('unverified_amount'),
                currency=row.get('currency') or 'CNY',uncertain=not row.get('fingerprint'),status=kind(row))
    item['candidate_names']=candidate_names(db,receipt,row)
    if root:
        item=dict(links[key])
    # 行政成员参与沟通，不作为客户负责人，也不额外发送核对通知。
    item['invited']=sorted((set(item.get('invited',[])) | {p['id'] for p in admins} |
                            set(owners)) - set(item['owners']) - {item['sender']})
    links[key] = item
    if automatic:
        # 已通过同图分组铃铛通知。自动 @ 不登记为人工指定的参与者。
        entries=list(receipt.results[payments.KEY])
        i=next(i for i,r in enumerate(entries) if r['image']==row['image'] and r['line']==row['line'])
        entries[i]=dict(entries[i],delivery=dict(row['delivery'],thread_ref=str(ref)))
        receipt.results={**receipt.results,payments.KEY:entries}
        affected=set(selected)
    else:
        if data.assigned or root:
            record_event(receipt,row,user,user.full_name or user.username,'子会话追加 @' if root else '创建子会话','、'.join(names))
        affected=attach_participants(db,receipt,row,selected,ref)
    payloads = []
    if data.notify:
        from project_chat_crud import _notification_payloads
        payloads = _notification_payloads(notifications(db,item,selected,user))
    receipt.results = {**receipt.results,KEY:links}
    mention = '@全体（销售部+客户部）' if data.all_staff and not excluded else ' '.join('@'+name for name in names)
    position = f"流水截图 · 第{number}笔" if number else '流水截图 · 笔次待核实'
    content = mention+' 【进账核对】'+position+' · '+item['status']+' · '+item['payer']+'\n'+(data.text.strip() or '请协助确认这笔进账归属。')+' 请在该子会话窗口沟通。'
    message = chat.send(db,user,room,ThreadMessage(client_message_id=uuid4() if root else ref,content=content,
                        reply_to_id=root.id if root else None,mentioned_user_ids=selected))
    if missing:
        chat.publish(db,chat.require_room(db,user,room),missing,members_changed=True)
    broadcast_to_users(affected|{user.id},{'type':'incoming_assignments_changed'})
    if payloads:
        from project_chat_crud import _dispatch_notifications
        _dispatch_notifications(payloads)
    return dict(room=str(room),message=str(root.id) if root else message['id'])


@router.get('/{room}/{ref}/review')
def thread_review(room:UUID,ref:UUID,uid:UUID,db=Depends(get_db),user=Depends(actor)):
    """只读当前子会话对应的已保存结果，不触发重新核对或发送通知。"""
    from incoming_assignments import _result_fields, _summary_status, supervisor, authorized_rows
    from permission_service import get_user_permission_codes
    finance_room(db,user,room)
    receipt = db.get(Receipt,uid)
    results = (receipt.results or {}) if receipt else {}
    for key,item in (results.get(KEY) or {}).items():
        if item['room']!=str(room) or item['client_id']!=str(ref) or not root_message(db,room,item):
            continue
        entry = next((r for r in numbered_rows(results) if thread_key(uid,r,results)==key),None)
        if not entry:
            break
        row = dict(entry,account=receipt.account,receipt=str(uid))
        result = dict(_result_fields(row),account=receipt.account,match_status=_summary_status(row),
                      review_kind=kind(row),source_line=source_line(row),transaction_no=row.get('transaction_no'),bank=item['bank'])
        result['candidate_names']=item.get('candidate_names',[])
        # 群内展示核对结论，只有原有核对权限的成员才能继续查询候选明细。
        admin = can_manage_hr(db,user)
        delivery=row.get('delivery') or {}
        if not admin and str(user.id) in delivery.get('managers',{}):
            if any(owner==str(user.id) for owner,_,_ in authorized_rows(db,user,[row],include_matched=True)):
                result['manager_id']=str(user.id)
        if admin or result.get('manager_id'):
            from incoming_comparisons import display_update
            if fields := display_update(row,receipt.results.get('_comparison_details',{}).get('_display')):
                result['display_update'] = fields
            result['comparison_restricted']=not admin and not supervisor(user)
            result.update(receipt=str(uid),image=row['image'],line=row['line'],comparison_ref=row.get('comparison_ref'))
            final=delivery.get('final') or {}
            responsible=result.get('manager_id') and (not final or final.get('owner_id')==result['manager_id'])
            if pending(row) and not row.get('payer_review') and not refund_review(row) and ((admin and supervisor(user)) or responsible) and (
                    set(get_user_permission_codes(db,user.id)) & {'*','projects:write','finance:write'}):
                result.update(can_match=True,fingerprint=row.get('fingerprint'),edited_at=row.get('edited_at'),
                              assignment_token=identity(row),status=kind(row),manager=user.full_name or user.username,
                              assigned_client=delivery.get('client_name'))
        return result
    raise HTTPException(404,'该流水已变更或子会话已撤回，无法查看核对结果')


@router.get('/{room}/{ref}/source')
def thread_source(room:UUID,ref:UUID,uid:UUID,db=Depends(get_db),user=Depends(actor)):
    finance_room(db,user,room)
    receipt = db.get(Receipt,uid)
    results = (receipt.results or {}) if receipt else {}
    for key,item in (results.get(KEY) or {}).items():
        if item['room']!=str(room) or item['client_id']!=str(ref) or not root_message(db,room,item):
            continue
        owner,image,_ = key.split('/',2)
        if owner!=str(uid) or UUID(image) not in screenshots.valid_references(receipt.content):
            break
        entry = next((r for r in numbered_rows(results) if thread_key(uid,r,results)==key), {})
        number = source_line(entry) or item.get('source_line')
        return dict(source_line=number,transaction_no=entry.get('transaction_no') or item.get('transaction_no'),screenshot=f'![截图]({screenshots.signed_reference(image)})')
    raise HTTPException(404,'该流水截图已删除或关联已失效')


@router.get('/{room}')
def threads(room:UUID,db=Depends(get_db),user=Depends(actor),uid:UUID|None=None,ref:UUID|None=None):
    finance_room(db,user,room)
    receipts=db.query(Receipt.id,Receipt.results[KEY])
    if uid:
        receipts=receipts.filter(Receipt.id==uid)
    links = {UUID(item['client_id']):dict(item,receipt=str(receipt_id)) for receipt_id,data in receipts
             for item in (data or {}).values() if item['room']==str(room) and (not ref or item['client_id']==str(ref))}
    if not links:
        return []
    roots = {m.id:m for m in db.query(DiscussionMessage).filter(DiscussionMessage.room_id==room,
        DiscussionMessage.recalled_at.is_(None),DiscussionMessage.client_message_id.in_(links.keys()))
        if str(m.sender_id)==links[m.client_message_id]['sender']}
    if not roots:
        return []
    rows = db.query(DiscussionMessage).filter(DiscussionMessage.room_id==room,DiscussionMessage.recalled_at.is_(None),
            DiscussionMessage.reply_to_id.in_(roots.keys())).order_by(DiscussionMessage.id).all()
    result = {i:dict(**links[m.client_message_id],id=str(i),messages=[]) for i,m in roots.items()}
    messages = [*roots.values(),*rows]
    mentioned = {mid for mid, in db.query(DiscussionMention.message_id).filter(
        DiscussionMention.user_id==user.id,DiscussionMention.message_id.in_([m.id for m in messages]))}
    from discussion_message_actions import load as load_actions
    actions = load_actions(db, [m.id for m in messages], user.id)
    for m in messages:
        action = actions.get(m.id, {})
        result[m.reply_to_id or m.id]['messages'].append(dict(id=str(m.id),author=m.sender_name,
            author_id=str(m.sender_id),is_acknowledged=action.get('is_acknowledged',False),
            acknowledgements=[dict(userId=str(a['user_id']), userName=a['user_name'],
                                   acknowledgedAt=a['acknowledged_at'].isoformat()) for a in action.get('acknowledgements',[])],
            at=api_time(m.created_at).isoformat(),text=m.content,mentioned=m.id in mentioned))
    # 单次读取全部未读提醒，群内 @ 和铃铛可能同时指向同一笔流水。
    unread = {str(nid):(str(uid),kind) for nid,uid,kind in db.query(AppNotification.id,AppNotification.related_entity_id,AppNotification.notification_type).filter(
        AppNotification.recipient_user_id==user.id,AppNotification.notification_type.in_(['incoming_thread',REPLY_MENTION]),
        AppNotification.is_read.is_not(True),AppNotification.related_entity_id.in_(links.keys()))}
    unread_refs = {uid for uid,_ in unread.values()}
    unread_mentions = {mid for mid, in db.query(DiscussionMention.message_id).join(
        AppNotification,AppNotification.id==DiscussionMention.notification_id).filter(
        DiscussionMention.user_id==user.id,DiscussionMention.message_id.in_(mentioned),
        AppNotification.is_read.is_not(True))} if mentioned else set()
    for item in result.values():
        item['participants'] = sorted(thread_participants(item) | {m['author_id'] for m in item['messages']})
        for m in item['messages']:
            m['unread_mention'] = int(m['id']) in unread_mentions
        item['unread'] = item['client_id'] in unread_refs or any(m['unread_mention'] for m in item['messages'])
        for reply in item.pop('replies',[]):
            data = dict(reply)
            data['is_acknowledged'] = any(a['userId']==str(user.id) for a in data.get('acknowledgements',[]))
            data['notice_id'] = data.pop('notice_ids',{}).get(str(user.id))
            data['mentioned'] = str(user.id) in data.pop('recipients',[])
            data['unread_mention'] = data['mentioned'] and unread.get(data['notice_id']) == (item['client_id'],REPLY_MENTION)
            item['messages'].append(data)
        item['messages'].sort(key=lambda m:m['at'])
    return sorted(result.values(),key=lambda t:t['messages'][-1]['at'],reverse=True)


def notifications(db,item,owners,user):
    from crud import create_notifications_for_users
    return create_notifications_for_users(db,owners,title='进账子会话 · '+item['payer'][:80]+' · 请在该子会话窗口沟通',
        content=(user.full_name or user.username)+' 邀请你核实进账，请在该子会话窗口沟通。',
        notification_type='incoming_thread',related_entity_id=UUID(item['client_id']),
        created_at=now().replace(tzinfo=None),commit=False,batch=True)


@router.get('/locate/{ref}')
def locate(ref:UUID,db=Depends(get_db),user=Depends(actor),uid:UUID|None=None):
    room=finance_room(db,user)
    root=db.query(DiscussionMessage).filter_by(room_id=room,client_message_id=ref,recalled_at=None).first()
    if not root:
        raise HTTPException(404,'子会话已撤回或不存在')
    if (not db.query(AppNotification.id).filter_by(recipient_user_id=user.id,related_entity_id=ref)
            .filter(AppNotification.notification_type.in_(['incoming_thread',REPLY_MENTION])).first()
            and not db.get(DiscussionMention,(root.id,user.id))):
        receipt=db.get(Receipt,uid) if uid else None
        rows=[dict(r,account=receipt.account) for r in receipt.results.get(payments.KEY,[])
              if (r.get('delivery') or {}).get('thread_ref')==str(ref)] if receipt else []
        if not rows or not any(authorized_rows(db,user,rows,include_matched=True,observe=True)):
            raise HTTPException(403,'没有该子会话通知')
    return dict(room=str(room),message=str(root.id))


def thread_participants(item):
    ids = {item['sender'], *item['owners'], *item.get('invited',[])}
    for reply in item.get('replies',[]):
        ids.update(reply.get('recipients',[]))
        if reply.get('author_id'):
            ids.add(reply['author_id'])
    return ids


class Reply(BaseModel):
    receipt: UUID
    root_id: str | None = Field(default=None, max_length=20)
    client_id: UUID
    text: str = Field(min_length=1,max_length=2000)
    owners: list[UUID] = Field(default_factory=list,max_length=20)
    invite: bool = False
    reply_to: str | None = Field(default=None,max_length=36)
    inline_mentions: bool = False
    auto_quote: bool = False
    mention_all: bool = False
    mention_managers: bool = False
    mention_departments: list[str] = Field(default_factory=list,max_length=100)


@router.put('/{room}/{ref}/mentions/read')
def read_reply_mentions(room:UUID,ref:UUID,ids:list[UUID],db=Depends(get_db),user=Depends(actor)):
    finance_room(db,user,room)
    if not db.query(DiscussionMessage.id).filter_by(room_id=room,client_message_id=ref,recalled_at=None).first():
        raise HTTPException(404,'子会话不存在或已撤回')
    from chat_message_notifications import mark_notifications_read
    count=mark_notifications_read(db.query(AppNotification).filter_by(
        recipient_user_id=user.id,related_entity_id=ref,notification_type=REPLY_MENTION
    ).filter(AppNotification.id.in_(ids),AppNotification.is_read.is_not(True)))
    if count:
        db.commit()
        chat.publish(db,{'id':str(room)},[user.id],kind='incoming_thread')
    return dict(count=count)


class ThreadAcknowledgement(BaseModel):
    receipt: UUID
    enabled: bool


@router.put('/{room}/{ref}/replies/{message_id}/acknowledgement')
def acknowledge_reply(room:UUID,ref:UUID,message_id:UUID,data:ThreadAcknowledgement,db=Depends(get_db),user=Depends(actor)):
    finance_room(db,user,room)
    receipt=locked_receipt(db,data.receipt)
    links = dict(receipt.results.get(KEY) or {})
    key=next((k for k,v in links.items() if v['client_id']==str(ref) and v['room']==str(room)),None)
    if not key or not root_message(db,room,links[key]):
        raise HTTPException(404,'子会话不存在或已撤回')
    item = links[key]
    replies = list(item.get('replies',[]))
    index = next((i for i,m in enumerate(replies) if m['id']==str(message_id)),None)
    if index is None:
        raise HTTPException(404,'回复不存在')
    message = replies[index]
    if message.get('author_id')==str(user.id):
        raise HTTPException(400,'不能确认收到自己的消息')
    actions = {a['userId']:a for a in message.get('acknowledgements',[])}
    if data.enabled:
        actions.setdefault(str(user.id),dict(userId=str(user.id),userName=user.full_name or user.username,
                                             acknowledgedAt=now().isoformat()))
        notice = message.get('notice_ids',{}).get(str(user.id))
        if notice:
            from chat_message_notifications import mark_notifications_read
            mark_notifications_read(db.query(AppNotification).filter_by(id=UUID(notice),
                recipient_user_id=user.id,related_entity_id=ref
            ).filter(AppNotification.notification_type.in_(['incoming_thread',REPLY_MENTION]),AppNotification.is_read.is_not(True)))
    else:
        actions.pop(str(user.id),None)
    replies[index] = dict(message,acknowledgements=list(actions.values()))
    links[key] = dict(item,replies=replies)
    receipt.results={**receipt.results,KEY:links}
    members={uid for uid, in db.query(DiscussionMember.user_id).filter_by(room_id=room)}
    db.commit()
    chat.publish(db,{'id':str(room)},members,kind='incoming_thread',message_id=None)
    return dict(saved=True)


@router.get('/{room}/invite-options')
def invite_options(room:UUID,db=Depends(get_db),user=Depends(actor)):
    spec=chat.require_room(db,user,finance_room(db,user,room))
    staff,admins=audience(db,room,user)
    people={p['id']:p for p in [*staff,*admins]}
    return [people[str(p.id)] for p in discussion_mentions.eligible_users(db,spec,{UUID(i) for i in people})]


@router.post('/{room}/{ref}/reply')
def reply(room:UUID,ref:UUID,data:Reply,db=Depends(get_db),user=Depends(actor)):
    finance_room(db,user,room)
    receipt=locked_receipt(db,data.receipt)
    links = dict(receipt.results.get(KEY) or {})
    key=next((k for k,v in links.items() if v['client_id']==str(ref) and v['room']==str(room)),None)
    root = root_message(db,room,links[key]) if key else None
    if not root:
        raise HTTPException(404,'子会话不存在或已撤回')
    if data.root_id is not None and data.root_id != str(root.id):
        raise HTTPException(409,'发送目标与当前子会话不一致，请重新打开原子会话')
    item=dict(links[key])
    if not data.text.strip():
        raise HTTPException(422,'请填写回复')
    if any(m['id']==str(data.client_id) for m in item.get('replies',[])):
        return dict(saved=True)
    quoted_author = None
    if data.reply_to:
        quoted = next((m for m in item.get('replies',[]) if m['id']==data.reply_to),None)
        if quoted:
            quoted_author = UUID(quoted['author_id'])
        elif data.reply_to == str(root.id):
            quoted_author = root.sender_id
        elif data.reply_to.isascii() and data.reply_to.isdigit() and int(data.reply_to)<2**63:
            quoted_author = db.query(DiscussionMessage.sender_id).filter_by(
                room_id=room,reply_to_id=root.id,id=int(data.reply_to),recalled_at=None).scalar()
        if not quoted_author:
            raise HTTPException(409,'引用消息已撤回或不属于当前子会话')
    members={uid for uid, in db.query(DiscussionMember.user_id).filter_by(room_id=room)}
    recipients=set(data.owners)-{user.id}
    if data.invite:
        allowed={UUID(p['id']) for p in invite_options(room,db,user)}
        if not recipients or not recipients.issubset(allowed):
            raise HTTPException(422,'只能邀请客户部、销售部、行政与财务部的在职人员')
        missing=recipients-members
        if missing:
            last=db.query(DiscussionMessage.id).filter_by(room_id=room).order_by(DiscussionMessage.id.desc()).first()
            discussion_mentions.join_members(db,room,sorted(missing),last[0] if last else 0)
            members.update(missing)
        item['invited']=sorted(set(item.get('invited',[]))|set(map(str,recipients)))
    if not recipients.issubset(members):
        raise HTTPException(409,'接收人已不在群内，请刷新')
    explicit = recipients.copy()
    # 引用时系统补上的 @ 只提醒原作者，不追加财务核对责任。
    if data.auto_quote:
        explicit.discard(quoted_author)
    if not data.invite and data.inline_mentions:
        from chat_inline_mentions import complete_mentions
        checked = complete_mentions(db, 'discussion', room, user.id, data.text, recipients, mention_all=data.mention_all)
        # 文字只能提醒已有参与人，不新增财务核对责任或扩大子会话可见范围。
        if checked != recipients:
            participants = {UUID(uid) for uid in thread_participants(item)}
            participants.update(uid for uid, in db.query(DiscussionMessage.sender_id).filter_by(
                room_id=room, reply_to_id=root.id, recalled_at=None))
            if not (checked - recipients).issubset(participants):
                raise HTTPException(422, '请从 @ 列表选择子会话外的人员')
            recipients = checked
    if not data.invite and (data.mention_all or data.mention_managers or data.mention_departments):
        from chat_mention_recipients import department_recipients, manager_role_user_ids
        participants = {UUID(uid) for uid in thread_participants(item)}
        participants.update(uid for uid, in db.query(DiscussionMessage.sender_id).filter_by(
            room_id=room,reply_to_id=root.id,recalled_at=None))
        scope = (members & participants) - {user.id}
        scope = {uid for uid, in db.query(AppUser.id).filter(AppUser.id.in_(scope),
                 AppUser.is_active.is_(True),AppUser.is_deleted.is_not(True))}
        if data.mention_all:
            recipients.update(scope)
        if data.mention_managers:
            recipients.update(scope & manager_role_user_ids(db))
        recipients.update(department_recipients(db,scope,user,data.mention_departments))
    names = [u.full_name or u.username for u in db.query(AppUser).filter(AppUser.id.in_(recipients),AppUser.is_active.is_(True),AppUser.is_deleted.is_not(True))]
    if len(names)!=len(recipients):
        raise HTTPException(409,'接收人已停用，请刷新')
    message=dict(id=str(data.client_id),author=user.full_name or user.username,author_id=str(user.id),
                 at=now().isoformat(),text=('' if data.inline_mentions else ''.join('@'+n+' ' for n in names))+data.text.strip(),
                 reply_to=data.reply_to,
                 recipients=list(map(str,recipients)))
    affected=set()
    if explicit and not data.invite:
        eligible={UUID(p['id']) for p in primary_users(db,room,user)}
        row=next((dict(r,account=receipt.account) for r in receipt.results.get(payments.KEY,[])
                  if thread_key(data.receipt,r,receipt.results)==key),None)
        if row and pending(row):
            affected=attach_participants(db,receipt,row,explicit & eligible,ref)
    # 回复只记录逐条未读状态，走会话事件刷新，不推送业务铃铛。
    from crud import create_notifications_for_users
    notices = create_notifications_for_users(db,list(recipients),title='进账子会话提及',
        content='子会话中有人提及你',notification_type=REPLY_MENTION,related_entity_id=ref,
        created_at=now().replace(tzinfo=None),commit=False,batch=True) if recipients else []
    message['notice_ids'] = {str(n.recipient_user_id):str(n.id) for n in notices}
    links[key]=dict(item,replies=[*item.get('replies',[]),message])
    receipt.results={**receipt.results,KEY:links}
    db.commit()
    if affected:
        broadcast_to_users(affected|{UUID(item['sender'])},{'type':'incoming_assignments_changed'})
    chat.publish(db,{'id':str(room)},members,kind='incoming_thread',message_id=None,members_changed=data.invite)
    return dict(saved=True)
