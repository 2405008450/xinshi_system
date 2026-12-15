"""凯琛笔译对账单按原订单读取证件分类，历史快照不参与刷新。"""
import re

from models import Client
from translation_certificate_rates import CLIENT, DIRECTIONS, attach_categories, chinese_english


def direction(value):
    parts = re.split(r'[；;,，、\n]+', value or '')
    if not any(map(chinese_english, parts)):
        return value
    return '；'.join(dict.fromkeys(DIRECTIONS[0] if chinese_english(pair) else pair.strip() for pair in parts))


def merge(summary, rows):
    """保留各订单分类的对应关系，供预览在分类变更后重新汇总。"""
    if not rows or 'file_type_secondary' not in rows[0]:
        return
    categories = {}
    for line in rows:
        categories.update(line.get('certificate_categories') or {line['task_id']:line.get('file_type_secondary') or ''})
    summary['certificate_categories'] = categories
    summary['file_type_secondary'] = '、'.join(dict.fromkeys(filter(None, categories.values())))


def refresh(db, client_id, payload):
    """只更新本次展示使用的工作区副本，不改账单金额、人工调整或已归档内容。"""
    if db is None or not payload.get('tasks'):
        return
    client = db.get(Client, client_id)
    if not client or (client.client_short_name or '').strip() != CLIENT:
        return
    active = {board['id'] for board in payload['boards'] if board.get('status') != 'void'}
    orders, lines = {}, []
    for task in payload['tasks'].values():
        if task.get('board_id') not in active and not task.get('pending'):
            continue
        if task.get('origin_client_id') and str(task['origin_client_id']) != str(client_id):
            continue
        for line in task['rows']:
            key = line.get('task_id') or task['id']
            orders[key] = dict(id=key, root_id=line['root_id'], client_short_name=CLIENT)
            lines.append((key, line))
    attach_categories(db, list(orders.values()))
    for key, line in lines:
        line['file_type_secondary'] = orders[key].get('certificate_category') or ''
        line['language_pair'] = direction(line.get('language_pair'))
