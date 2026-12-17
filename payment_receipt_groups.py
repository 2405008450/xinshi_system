"""进账原图在同一账户内的归组。只合并展示，不合并凭证或付款。"""
from collections import defaultdict
from datetime import datetime
import re
from uuid import UUID

from chat_time import api_time
from editor_screenshot_models import EditorScreenshot as Image
import editor_screenshot_service as screenshots

# 旧档可含无签名的引用。只在读取时隔离其他图片，不补签或放宽写入校验。
_ARCHIVE_REFERENCE = re.compile(
    rf'(?P<marker>!\[截图\]\()?(?P<reference>{screenshots.REFERENCE_RE.pattern}(?:#[0-9a-fA-F]{{64}})?)(?(marker)\))'
)


def _image_content(content, uid):
    reference = None
    image_id = UUID(uid)

    def keep_current(match):
        nonlocal reference
        if image_id not in screenshots.references(match.group('reference')):
            return ''
        reference = match.group('reference')
        return match.group(0)

    text = _ARCHIVE_REFERENCE.sub(keep_current, content).strip()
    return text, reference, _ARCHIVE_REFERENCE.sub('', text).strip()


def active_file(row, image):
    return UUID(str(image)) in screenshots.references(row.content)


def _stamp(value, fallback):
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            value = None
    return api_time(value or fallback)


def _archive_time(row):
    return _stamp(row.results.get('_archived_at'), row.confirmed_at or row.created_at)


def _events(row, image):
    return [e for e in row.results.get('_events', []) if e.get('image') == image]


def _operation_time(row, image):
    archived = _archive_time(row)
    return max([archived, *(_stamp(e.get('at'), archived) for e in _events(row, image))])


def latest_file(groups):
    """即使最近几页全是已删除记录，银行入口仍能重提最后上传的有效原图。"""
    newest = max((pair for group in groups for pair in group if active_file(*pair)),
                 key=lambda pair: (_archive_time(pair[0]), _operation_time(*pair), pair[1]), default=None)
    if not newest:
        return None
    row,image = newest
    return dict(receipt=str(row.id),image=image,revision=row.revision,archived_at=_archive_time(row))


def table_key(table):
    """整张表逐格一致才归组，忽略耗时和识别时间，保留行序、空格、空列和跨行列。"""
    if not isinstance(table, dict):
        return None
    rows = table.get('rows')
    if not isinstance(rows, list) or len(rows) < 2:
        return None
    if any(not isinstance(row, list) or any(
            not isinstance(cell, dict) or not isinstance(cell.get('text', ''), str)
            for cell in row) for row in rows):
        return None
    if not any(str(c.get('text') or '').strip() for c in rows[0]) or not any(
            str(c.get('text') or '').strip() for row in rows[1:] for c in row):
        return None
    from incoming_payments import row_signature
    # 仅限文件分组：旧广发表格可能把“收入 φ 支出”识别成单个表头。
    # 新版六列表必须整列支出为空，且每行列数完整，才能与相同五列表归组。
    # 不改 table、金额或收支方向，实际匹配仍使用原始识别结果。
    header = [re.sub(r'[^一-鿿]', '', c.get('text', '')) for c in rows[0]]
    five = ['交易时间','币种','收入支出','对方账号','对方户名']
    six = ['交易时间','币种','收入','支出','对方账号','对方户名']
    if header in (five,six) and all(len(r)==len(header) for r in rows) and all(
            c.get('rowspan',1)==c.get('colspan',1)==1 for r in rows for c in r):
        if header==five:
            return ('gf-table',tuple(row_signature(r) for r in rows[1:]))
        if all(not r[3].get('text', '').strip() for r in rows[1:]):
            return ('gf-table',tuple(row_signature(r[:3]+r[4:]) for r in rows[1:]))
    return tuple(row_signature(row) for row in rows)


def grouped_files(db, account, *, include_drafts=False):
    """返回 [[(Receipt, image字符串), ...], ...]。每组有效原件优先，组间按最近操作降序。"""
    from finance_payment_screenshots import Receipt
    query = db.query(Receipt).filter_by(account=account)
    if not include_drafts:
        query = query.filter(Receipt.draft_key.is_(None))
    pairs = []
    for row in query:
        ids = screenshots.references(row.content)
        for event in row.results.get('_events', []):
            if event.get('image'):
                ids.add(UUID(event['image']))
        pairs.extend((row, str(image)) for image in ids)
    ids = {UUID(image) for _, image in pairs}
    digests = {str(uid): digest for uid, digest in
               db.query(Image.id, Image.blob_sha256).filter(Image.id.in_(ids))} if ids else {}

    # 一份文件可能与另一份同图、与第三份同表，需在分页前合并传递关系。
    parents = list(range(len(pairs)))

    def root(i):
        while i != parents[i]:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    first = {}
    from icbc_matching import mobile_parser
    parse_mobile = mobile_parser(account)
    mobile_transactions = defaultdict(set)
    for i, (row, image) in enumerate(pairs):
        identity = ('blob', digests.get(image) or image)
        parents[root(i)] = root(first.setdefault(identity, i))
        if parse_mobile:
            # 手机流水以最新完整明细归组。招行和支付宝一图可有多笔，交易日期在金额行之外。
            table = row.results.get(image)
            if table is None:
                table = next((e['table'] for e in reversed(_events(row, image)) if e.get('table') is not None
                              and e.get('action') in ('原存档','提取','重新提取')), None)
            if table_key(table) is not None:
                entries = list(parse_mobile(table))
                if entries and all(e.get('fingerprint') for e in entries):
                    mobile_transactions[identity].add(tuple(
                        (e['fingerprint'], e.get('currency','CNY'), e['serial'],
                         e['counterparty'], e.get('date_only',False)) for e in entries
                    ))
            continue
        # 重提可能纠正表头或列顺序，仍应保留与旧存档的关联。
        tables = [row.results.get(image)]
        tables.extend(e.get('table') for e in _events(row, image)
                      if e.get('action') in ('原存档','提取','重新提取'))
        for table in tables:
            signature = table_key(table)
            if signature:
                parents[root(i)] = root(first.setdefault(('table', signature), i))

    # 同一原件的不同上传有冲突时仅按原件合并，避免将两笔不同交易串成一组。
    for identity, transactions in mobile_transactions.items():
        if len(transactions) == 1:
            transaction, = transactions
            i = first[identity]
            parents[root(i)] = root(first.setdefault(('mobile', transaction), i))

    groups = defaultdict(list)
    for i, pair in enumerate(pairs):
        groups[root(i)].append(pair)

    def order(pair):
        row, image = pair
        return _operation_time(row, image), str(row.id), image

    def priority(pair):
        row, image = pair
        entries = [r for r in row.results.get('_incoming', []) if r.get('image') == image]
        return (active_file(*pair), any(r.get('target') for r in entries),
                any(r.get('history') or r.get('reviewed_at') for r in entries),
                any(not r.get('excluded') for r in entries), order(pair))

    for group in groups.values():
        group.sort(key=priority, reverse=True)
    return sorted(groups.values(), key=lambda group: max(map(order, group)), reverse=True)


def describe_group(group):
    """保留每次操作的凭证和原图定位信息；同一凭证中的其他图片不随本组返回。"""
    current, image = group[0]
    content = ''
    events = []
    files = []
    for row, uid in group:
        archived = _archive_time(row)
        text, reference, note = _image_content(row.content, uid)
        if row is current and uid == image:
            content = text
        file = dict(receipt=str(row.id), image=uid, revision=row.revision, note=note,
                    reference=reference, deleted=not active_file(row, uid), archived_at=archived)
        if not file['deleted']:
            files.append(file)
        records = _events(row, uid)
        original = row.results.get(uid)
        if not any(e.get('table') is not None for e in records) and original is not None:
            records.insert(0, dict(action='原存档', at=archived, actor=row.confirmed_name or '历史记录', table=original))
        for i, event in enumerate(records):
            at = event.get('at')
            if event.get('action') == '原存档' and isinstance(event.get('table'), dict):
                at = event['table'].get('read_at') or archived
            events.append({**event, **file, 'at': _stamp(at, archived), 'sequence': i})
    events.sort(key=lambda e: (e['at'], e['receipt'], e['sequence']), reverse=True)
    first = min(group, key=lambda p: (api_time(p[0].created_at), str(p[0].id), p[1]))
    archived = _archive_time(current)
    results = {'_archived_at': archived.isoformat() if current.results.get('_archived_at') else None}
    if files and image in current.results:
        results[image] = current.results[image]
    manual_excluded = sum(1 for r in current.results.get('_incoming', [])
                          if r.get('image') == image and r.get('excluded')
                          and (r.get('resolution') == '人工剔除' or r.get('reason') == '人工剔除'))
    return dict(file_key=f'{first[0].id}:{first[1]}', id=str(current.id), receipt=str(current.id),
                revision=current.revision, image=image, deleted=not files, content=content, manual_excluded=manual_excluded,
                confirmed_at=api_time(current.confirmed_at), confirmed_name=current.confirmed_name,
                archived_at=archived, results=results, files=files, events=events)
