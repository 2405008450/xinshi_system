"""内部财务群的流水讨论。群消息和 @ 通知沿用原讨论服务，凭证只保存首条消息的关联。"""
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from database import get_db
from models import AppUser, AppNotification
from chat_time import api_time, now
from incoming_assignments import recipients,route_key,display_rows
from notification_ws import broadcast_to_users
from discussion_chat_models import DiscussionMessage, DiscussionMember, DiscussionMention
import discussion_chat_service as chat
import discussion_mentions
import editor_screenshot_service as screenshots
from organization_service import department_condition
from routers.discussion_chat import MessageCreate, actor
from incoming_assignments import (Receipt, payments, write, pending, can_manage_hr, managers,
    locked_receipt, identity, kind, prepare_amounts, responsibility_states, BANKS)

router = APIRouter(prefix='/incoming-threads',tags=['进账子会话'])
ROOM = '内部财务群'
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


def primary_users(db,room_id,user):
    states,_,_ = responsibility_states(db)
    ids = {str(p['id']) for state in states.values() for p in state['primaries'] if p.get('id')}
    members = {uid for uid, in db.query(DiscussionMember.user_id).filter_by(room_id=room_id)}
    return [dict(id=str(p.id),name=p.full_name or p.username,member=p.id in members)
            for p in managers(db).order_by(AppUser.username) if str(p.id) in ids and p.id!=user.id]


def audience(db,room,user):
    members = {uid for uid, in db.query(DiscussionMember.user_id).filter_by(room_id=room)}
    admins = db.query(AppUser).filter(AppUser.is_active.is_(True),AppUser.is_deleted.is_(False),
                                     department_condition(db,['行政部','行政部门']))
    def people(query):
        return [dict(id=str(p.id),name=p.full_name or p.username,member=p.id in members)
                for p in query.order_by(AppUser.username) if p.id!=user.id]
    return people(managers(db)),people(admins)


def source_line(row):
    number = row.get('source_line') or (row.get('boc_evidence') or {}).get('time_line') or row.get('line')
    return number if isinstance(number,int) and number>0 else None


def current(db,user,uid,image,line,token):
    if not can_manage_hr(db,user):
        raise HTTPException(403,'仅行政部可从进账流水发起讨论')
    rows = [dict(r) for r in display_rows(db) if r['receipt']==str(uid)
            and r['image']==str(image) and r['line']==line and identity(r)==token]
    payments.show_duplicate_payments(rows,payments.records(db))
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


def thread_key(uid,row):
    return '/'.join([str(uid),row['image'],identity(row)])


@router.get('/options')
def options(uid:UUID,image:UUID,line:int,token:str,db=Depends(get_db),user=Depends(write)):
    row = current(db,user,uid,image,line,token)
    room = finance_room(db,user)
    receipt = db.get(Receipt,uid)
    existing = (receipt.results.get(KEY) or {}).get(thread_key(uid,row))
    if existing:
        root = root_message(db,room,existing)
        if root:
            return dict(room=str(room),message=str(root.id))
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


class ThreadMessage(MessageCreate):
    # 仅内部使用，批量名单由服务端按部门生成。
    mentioned_user_ids: list[UUID]


def root_message(db,room,item):
    return db.query(DiscussionMessage).filter_by(room_id=room,client_message_id=UUID(item['client_id']),
        sender_id=UUID(item['sender']),recalled_at=None).first()


@router.post('/start')
def start(data:Start,db=Depends(get_db),user=Depends(write)):
    room = finance_room(db,user,data.room)
    receipt = locked_receipt(db,data.uid)
    row = current(db,user,data.uid,data.image,data.line,data.token)
    links = dict(receipt.results.get(KEY) or {})
    key = thread_key(data.uid,row)
    if key in links:
        root = root_message(db,room,links[key])
        if root:
            return dict(room=str(room),message=str(root.id))
    staff,admins = audience(db,room,user)
    people = {p['id']:p for p in (staff if data.all_staff else primary_users(db,room,user))}
    owners = list(people) if data.all_staff else list(dict.fromkeys(map(str,data.owners)))
    if not owners or any(uid not in people for uid in owners):
        raise HTTPException(409,'客户主负责人已变化，请重新选择')
    selected = list(map(UUID,owners))
    missing = {UUID(p['id']) for p in admins if not p['member']} - set(selected)
    if not data.invite and (missing or any(not people[uid]['member'] for uid in owners)):
        raise HTTPException(409,'部分接收人或行政部成员尚未入群，请先确认邀请')
    if missing:
        eligible = discussion_mentions.eligible_users(db,chat.require_room(db,user,room),missing)
        if len(eligible)!=len(missing):
            raise HTTPException(409,'部分行政部成员没有会话权限，请核实')
        last = db.query(DiscussionMessage.id).filter_by(room_id=room).order_by(DiscussionMessage.id.desc()).first()
        discussion_mentions.join_members(db,room,sorted(missing),last[0] if last else 0)
    ref = uuid4()
    names = [people[uid]['name'] for uid in owners]
    item = dict(client_id=str(ref),sender=str(user.id),room=str(room),owners=owners,names=names,source_line=source_line(row),
                payer=row.get('payer') or '户名待核实',at=row.get('at'),bank=BANKS[row['account']],
                amount=row.get('amount') or row.get('possible_income') or row.get('unverified_amount'),
                currency=row.get('currency') or 'CNY',uncertain=not row.get('fingerprint'),status=kind(row))
    links[key] = item
    affected=attach_participants(db,receipt,row,selected,ref)
    payloads = []
    if data.notify:
        from project_chat_crud import _notification_payloads
        payloads = _notification_payloads(notifications(db,item,selected,user))
    receipt.results = {**receipt.results,KEY:links}
    mention = '@全体（销售部+客户部）' if data.all_staff else ' '.join('@'+name for name in names)
    position = f"原表第 {item['source_line']} 行" if item['source_line'] else '原表行号待核实'
    content = mention+' 【进账核对】'+position+' · '+item['status']+' · '+item['payer']+'\n'+(data.text.strip() or '请协助确认这笔进账归属。')+' 请在该子会话窗口沟通。'
    message = chat.send(db,user,room,ThreadMessage(client_message_id=ref,content=content,mentioned_user_ids=selected))
    if missing:
        chat.publish(db,chat.require_room(db,user,room),missing,members_changed=True)
    broadcast_to_users(affected|{user.id},{'type':'incoming_assignments_changed'})
    if payloads:
        from project_chat_crud import _dispatch_notifications
        _dispatch_notifications(payloads)
    return dict(room=str(room),message=message['id'])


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
        entry = next((r for r in results.get(payments.KEY,[]) if thread_key(uid,r)==key),None)
        if not entry:
            break
        row = dict(entry,account=receipt.account,receipt=str(uid))
        result = dict(_result_fields(row),account=receipt.account,match_status=_summary_status(row),
                      review_kind=kind(row),source_line=source_line(row),bank=item['bank'])
        # 群内展示核对结论，只有原有核对权限的成员才能继续查询候选明细。
        admin = can_manage_hr(db,user)
        delivery=row.get('delivery') or {}
        if not admin and str(user.id) in delivery.get('managers',{}):
            if any(owner==str(user.id) for owner,_,_ in authorized_rows(db,user,[row],include_matched=True)):
                result['manager_id']=str(user.id)
        if admin or result.get('manager_id'):
            result.update(receipt=str(uid),image=row['image'],line=row['line'],comparison_ref=row.get('comparison_ref'))
            final=delivery.get('final') or {}
            responsible=result.get('manager_id') and final.get('owner_id')==result['manager_id']
            if pending(row) and ((admin and supervisor(user)) or responsible) and (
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
        owner,image,token = key.split('/',2)
        if owner!=str(uid) or UUID(image) not in screenshots.valid_references(receipt.content):
            break
        number = item.get('source_line')
        if not number:
            number = next((source_line(r) for r in results.get(payments.KEY,[])
                           if r['image']==image and identity(r)==token),None)
        return dict(source_line=number,screenshot=f'![截图]({screenshots.signed_reference(image)})')
    raise HTTPException(404,'该流水截图已删除或关联已失效')


@router.get('/{room}')
def threads(room:UUID,db=Depends(get_db),user=Depends(actor)):
    finance_room(db,user,room)
    links = {UUID(item['client_id']):dict(item,receipt=str(uid)) for uid,data in db.query(Receipt.id,Receipt.results[KEY])
             for item in (data or {}).values() if item['room']==str(room)}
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
    for m in messages:
        result[m.reply_to_id or m.id]['messages'].append(dict(id=str(m.id),author=m.sender_name,
            at=api_time(m.created_at).isoformat(),text=m.content,mentioned=m.id in mentioned))
    # 单次读取全部未读提醒，群内 @ 和铃铛可能同时指向同一笔流水。
    unread = {str(uid) for uid, in db.query(AppNotification.related_entity_id).filter(
        AppNotification.recipient_user_id==user.id,AppNotification.notification_type=='incoming_thread',
        AppNotification.is_read.is_(False),AppNotification.related_entity_id.in_(links.keys()))}
    unread_mentions = {mid for mid, in db.query(DiscussionMention.message_id).join(
        AppNotification,AppNotification.id==DiscussionMention.notification_id).filter(
        DiscussionMention.user_id==user.id,DiscussionMention.message_id.in_(mentioned),
        AppNotification.is_read.is_(False))} if mentioned else set()
    for item in result.values():
        for m in item['messages']:
            m['unread_mention'] = int(m['id']) in unread_mentions
        item['unread'] = item['client_id'] in unread or any(m['unread_mention'] for m in item['messages'])
        for reply in item.pop('replies',[]):
            data = dict(reply)
            data['notice_id'] = data.pop('notice_ids',{}).get(str(user.id))
            data['mentioned'] = str(user.id) in data.pop('recipients',[])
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
def locate(ref:UUID,db=Depends(get_db),user=Depends(actor)):
    room=finance_room(db,user)
    root=db.query(DiscussionMessage).filter_by(room_id=room,client_message_id=ref,recalled_at=None).first()
    if not root:
        raise HTTPException(404,'子会话已撤回或不存在')
    if (not db.query(AppNotification.id).filter_by(recipient_user_id=user.id,notification_type='incoming_thread',
                                                 related_entity_id=ref).first()
            and not db.get(DiscussionMention,(root.id,user.id))):
        raise HTTPException(403,'没有该子会话通知')
    return dict(room=str(room),message=str(root.id))


class Reply(BaseModel):
    receipt: UUID
    client_id: UUID
    text: str = Field(min_length=1,max_length=2000)
    owners: list[UUID] = Field(default_factory=list,max_length=20)


@router.post('/{room}/{ref}/reply')
def reply(room:UUID,ref:UUID,data:Reply,db=Depends(get_db),user=Depends(actor)):
    finance_room(db,user,room)
    receipt=locked_receipt(db,data.receipt)
    links = dict(receipt.results.get(KEY) or {})
    key=next((k for k,v in links.items() if v['client_id']==str(ref) and v['room']==str(room)),None)
    if not key or not root_message(db,room,links[key]):
        raise HTTPException(404,'子会话不存在或已撤回')
    item=dict(links[key])
    if not data.text.strip():
        raise HTTPException(422,'请填写回复')
    if any(m['id']==str(data.client_id) for m in item.get('replies',[])):
        return dict(saved=True)
    members={uid for uid, in db.query(DiscussionMember.user_id).filter_by(room_id=room)}
    recipients=set(data.owners)-{user.id}
    if not recipients.issubset(members):
        raise HTTPException(409,'接收人已不在群内，请刷新')
    names = [u.full_name or u.username for u in db.query(AppUser).filter(AppUser.id.in_(recipients),AppUser.is_active.is_(True))]
    if len(names)!=len(recipients):
        raise HTTPException(409,'接收人已停用，请刷新')
    message=dict(id=str(data.client_id),author=user.full_name or user.username,author_id=str(user.id),
                 at=now().isoformat(),text=''.join('@'+n+' ' for n in names)+data.text.strip(),
                 recipients=list(map(str,recipients)))
    affected=set()
    if recipients:
        eligible={UUID(p['id']) for p in primary_users(db,room,user)}
        row=next((dict(r,account=receipt.account) for r in receipt.results.get(payments.KEY,[])
                  if thread_key(data.receipt,r)==key),None)
        if row and pending(row):
            affected=attach_participants(db,receipt,row,recipients & eligible,ref)
    notices = notifications(db,item,list(recipients),user) if recipients else []
    message['notice_ids'] = {str(n.recipient_user_id):str(n.id) for n in notices}
    links[key]=dict(item,replies=[*item.get('replies',[]),message])
    receipt.results={**receipt.results,KEY:links}
    from project_chat_crud import commit_chat_notifications
    commit_chat_notifications(db,notices)
    if affected:
        broadcast_to_users(affected|{UUID(item['sender'])},{'type':'incoming_assignments_changed'})
    chat.publish(db,{'id':str(room)},members,kind='incoming_thread',message_id=None)
    return dict(saved=True)
