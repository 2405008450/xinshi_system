"""银行流水与已有付款的核对信息，仅用于读取，不创建或修改付款。"""
from collections import defaultdict


def _review(row):
    from incoming_payments import account

    link = row['registered_link']
    conversion = link.get('conversion')
    keys = ('day', 'rate', 'converted', 'gap')
    if not isinstance(conversion, dict) or any(conversion.get(k) is None for k in keys):
        conversion = None
    return {
        'payment_id': link['payment_id'],
        **({'proof_count':link['customer_count']} if link.get('original_payment_id') else {}),
        'stage': link.get('stage'),
        'stage_label': link.get('stage_label'),
        'method': link.get('method'),
        'start_date': link.get('start_date'),
        'end_date': link.get('end_date'),
        'time': link.get('time'),
        'amount': link.get('amount'),
        'currency': link.get('currency') or 'CNY',
        'transaction_amount': row.get('amount'),
        'transaction_currency': row.get('currency') or 'CNY',
        # 人工核对时的折算快照，汇率更新后仍按当时口径展示，不计入实付。
        'conversion': {k: conversion[k] for k in keys} if conversion else None,
        'account': account(row),
        'payer': row.get('payer'),
        'at': row.get('at'),
        'date_only': bool(row.get('date_only')),
        'period': row['target'].get('period'),
        'reason': row.get('reason'),
        'resolution': row.get('resolution'),
        'reviewer': row.get('reviewer'),
        'reviewed_at': row.get('reviewed_at'),
        'match_note': row.get('match_note'),
        'difference_reason': row.get('difference_reason'),
    }


def _index(db):
    from incoming_payments import records

    # 与进账索引共享当前事务的行快照。核对、解除或重新提取替换快照后自动失效。
    rows = records(db)
    cache = db.info.get('icbc_review_index')
    if cache and cache[0] is rows:
        return cache[1]
    result = defaultdict(list)
    for row in rows:
        link = row.get('registered_link')
        target = row.get('target')
        if row.get('excluded') or not target or not link:
            continue
        # 合并单元的 roots 可能包含多个项目。仅实际登记付款的订单显示关联。
        source, _, detail = (link.get('payment_id') or '').rpartition(':')
        module, _, scope = source.partition(':')
        if not detail or module != target.get('module'):
            continue
        review = _review(row)
        if scope.startswith('project:'):
            result[scope].append(review)
            # 口译、标注和招聘的旧项目付款也可能由所属对账单带入。
            if module != 'translation' and target.get('board'):
                result[f"{module}:board:{target['board']}"].append(review)
        else:
            result[source].append(review)
    for items in result.values():
        items.sort(key=lambda item: (not bool(item['reason']), item['at'] or ''))
    db.info['icbc_review_index'] = rows, result
    return result


def _with_reviews(db, source, registration):
    reviews = _index(db).get(source)
    if not reviews or registration is None:
        return registration
    confirmation = registration.get('confirmation') or {}
    return {**registration, 'confirmation': {**confirmation, 'incoming_reviews': reviews}}


def with_project_reviews(db, uid, registration):
    return _with_reviews(db, f'project:{uid}', registration)


def with_board_reviews(db, board, registration):
    module = board['group'].split(':', 1)[0]
    return _with_reviews(db, f"{module}:board:{board['id']}", registration)


def with_special_reviews(db, client_id, key, registration):
    return _with_reviews(db, f'translation:special:{client_id}:{key}', registration)
