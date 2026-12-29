import json
from uuid import uuid4

from chat_catalog_sync import encode_catalog
from test_chat_participant_access import environment, project
from tools.chat_transfer import parse_transfer


def test_mixed_catalog_combines_member_counts_and_latest_mentions(environment):
    from sqlalchemy import event
    from models import (AnnotationChatMember, ChatProjectMemberPref, TranslationProject,
                        ChatProjectMessage, ChatProjectMention)
    from routers.chat_sessions import sessions
    db, (owner, member, outsider) = environment
    parent = project(db, owner)
    translated = TranslationProject(id=uuid4(), order_no='TP-SYNC', project_name='Sync', created_by=outsider.id)
    db.add_all([translated, AnnotationChatMember(project_id=parent.id, user_id=member.id,
                following=True, last_read_sequence=1, pinned=True, starred=False),
                ChatProjectMemberPref(project_id=translated.id, user_id=member.id, last_read_sequence=1)])
    for column, pid in [('annotation_project_id', parent.id), ('project_id', translated.id)]:
        message = ChatProjectMessage(id=uuid4(), **{column: pid}, sender_user_id=owner.id,
            sender_name=owner.username, content='test', message_type='user', sequence_no=1, event_data={})
        db.add_all([message, ChatProjectMention(id=uuid4(), message_id=message.id,
                    mentioned_user_id=member.id, mentioned_user_name=member.username)])
    db.commit()
    statements = []
    def record(conn, cursor, statement, params, context, many):
        statements.append(statement.lower())
    event.listen(db.get_bind(), 'before_cursor_execute', record)
    try:
        rows = sessions(db, member)['items']
    finally:
        event.remove(db.get_bind(), 'before_cursor_execute', record)
    assert {row['kind'] for row in rows} == {'annotation', 'translation'}
    assert all(row['member_count'] == 1 and row['last_message']['mentions_me'] for row in rows)
    assert not sessions(db, outsider)['items']
    counts = [sql for sql in statements if 'count(annotation_chat_member.user_id)' in sql]
    assert len(counts) == 1 and 'union all' in counts[0]
    assert not any(sql.startswith('select chat_project_mention.message_id ') for sql in statements)


def test_catalog_rechecks_visibility_and_preserves_legacy_clients(environment):
    from models import AnnotationChatMember
    from routers.chat_sessions import session_catalog
    db, (owner, member, outsider) = environment
    target = project(db, owner, 'AP-SYNC-001')
    link = AnnotationChatMember(project_id=target.id, user_id=member.id, following=True,
                                last_read_sequence=0, pinned=True, starred=False)
    db.add(link)
    db.commit()
    assert session_catalog(db, member)['items'][0]['project_id'] == target.id
    first = session_catalog(db, member, 'blocks1')
    assert len(first['blocks']) == 32
    assert session_catalog(db, member, 'blocks1', first['versions'])['blocks'] == []
    other = session_catalog(db, outsider, 'blocks1', first['versions'])
    assert len(other['blocks']) == 32 and not other['meta']['order']
    db.delete(link)
    db.commit()
    removed = session_catalog(db, member, 'blocks1', first['versions'])
    assert len(removed['blocks']) == 1 and removed['blocks'][0][1] == []
    assert removed['meta']['order'] == ''


def test_wire_sizes_and_metadata_only_update():
    data = dict(items=[dict(key=f'direct:{i}', kind='direct', project_id=str(i),
                            title=f'Contact {i}', unread=0, mention_unread=0, pinned=False,
                            starred=False, is_creator=False, mention_message_ids=[],
                            last_message=dict(preview='hello', sender_name='Alice'))
                       for i in range(800)], mention_total=0)
    actor = uuid4()
    first = encode_catalog(data, actor, '')
    same = encode_catalog(data, actor, first['versions'])
    assert same['blocks'] == [] and 'meta' not in same
    data['mention_total'] = 1
    meta = encode_catalog(data, actor, first['versions'])
    assert meta['blocks'] == [] and meta['meta']['mention_total'] == 1
    data['items'][0]['unread'] = 1
    changed = encode_catalog(data, actor, meta['versions'])
    assert len(changed['blocks']) == 1 and 'meta' not in changed
    sizes = [len(json.dumps(obj, separators=(',', ':')).encode()) for obj in (data, first, same, changed)]
    print('catalog bytes (legacy, first, same, changed)', sizes)
    assert sizes[1] < sizes[0] and max(sizes[2:]) < sizes[0] // 10


def test_gateway_body_time_uses_only_final_upstream():
    line = ('local [2026-12-29T15:26:35+08:00] "GET /api/chat/sessions HTTP/1.1" 200 203298 '
            'request_id=example upstream=cloud : cloud request_time=8.468 upstream_connect=- : 0.000 '
            'upstream_header=- : 2.706 upstream_response=1.400 : 7.068 server_timing="-" '
            'upstream_bytes="0 : 203298" upstream_encoding="gzip" sent_encoding="gzip"')
    row = parse_transfer(line)
    assert row['body_ms'] == 4362 and row['upstream_bytes'] == 203298
    assert row['attempts'] == 2 and not row['fallback']
    assert parse_transfer(line.replace('2.706', '-'))['body_ms'] is None
