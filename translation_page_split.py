"""逐页拆单。源文件保留逐页数值和撤销批次，业务单仍使用原订单及工作量表。"""
from __future__ import annotations

from collections import defaultdict
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, JSON, String, Uuid, inspect
from sqlalchemy.orm import Mapped, mapped_column

from models import Base


class TranslationPageSplit(Base):
    __tablename__ = 'translation_page_split'

    source_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey('translation_project.id', ondelete='CASCADE'), index=True)
    revision: Mapped[UUID] = mapped_column(Uuid, default=uuid4)
    file_name: Mapped[str] = mapped_column(String(255))
    page_counts: Mapped[list] = mapped_column(JSON)
    batches: Mapped[list] = mapped_column(JSON)


def ready(db):
    if not hasattr(db, 'info'):
        return False
    if '_page_split_ready' not in db.info:
        db.info['_page_split_ready'] = inspect(db.connection()).has_table(TranslationPageSplit.__tablename__)
    return db.info['_page_split_ready']


def project_id_of(row):
    return getattr(row, 'parent_project_id', None) or row.id


def number_of(row):
    return getattr(row, 'sub_order_no', None) or row.order_no


def page_label(pages):
    """连续页码压缩成区间。"""
    ranges = []
    for n in sorted(pages):
        if ranges and ranges[-1][1] == n - 1:
            ranges[-1][1] = n
        else:
            ranges.append([n, n])
    return '、'.join(str(a) if a == b else f'{a}–{b}' for a, b in ranges)


def children_of(record):
    return [child for batch in record.batches for child in batch['children']]


def attach_page_splits(db, projects=(), sub_orders=()):
    """按项目批量标注，编号以当前订单为准。只在上级附带汇总，不覆盖本单的独立计量。"""
    rows = [*projects, *sub_orders]
    for row in rows:
        row.page_split = None
    if not rows or not ready(db):
        return
    project_ids = {project_id_of(row) for row in rows}
    records = db.query(TranslationPageSplit).filter(TranslationPageSplit.project_id.in_(project_ids)).all()
    by_id = {row.id: row for row in rows}
    by_no = {number_of(row): row for row in rows}
    summaries = defaultdict(lambda: {'pages': 0, 'words': 0, 'files': 0})
    for record in records:
        if not record.batches:
            continue
        source = by_id.get(record.source_id)
        number = number_of(source) if source else record.batches[0]['source_no']
        children = children_of(record)
        taken = {page for child in children for page in child['pages']}
        remaining = [item['page'] for item in record.page_counts if item['page'] not in taken]
        info = dict(source_id=str(record.source_id), source_no=number, file_name=record.file_name,
                    total_pages=len(record.page_counts), remaining_pages=len(remaining))
        if source:
            source.page_split = dict(info, role='source', pages=remaining,
                                     label=f'已拆页 · 原单剩余 {len(remaining)}/{len(record.page_counts)} 页，单独计价')
            if 'remaining_certificate' in record.batches[-1]:
                certificate = record.batches[-1]['remaining_certificate']
                source.page_split['certificate'] = certificate
                if record.source_id == record.project_id:
                    source.project_file_type_level1 = '证件类' if certificate else None
                    source.project_file_type_level2 = (certificate or {}).get('category')
        for child in children:
            row = by_id.get(UUID(child['id']))
            if row:
                label = page_label(child['pages'])
                row.page_split = dict(info, role='child', pages=child['pages'],
                                      label=f'拆页子单 · {number} 第 {label} 页，单独计价')
                if 'certificate' in child:
                    row.page_split['certificate'] = child['certificate']
        while '.' in number:
            number = number.rsplit('.', 1)[0]
            if number in by_no:
                totals = summaries[number]
                totals['files'] += 1
                totals['pages'] += len(record.page_counts)
                totals['words'] += sum(item['words'] for item in record.page_counts)
    for number, totals in summaries.items():
        row = by_no[number]
        row.page_split = dict(role='summary', totals=totals, label=(
            f"含拆页 · {totals['files']} 个文件合计 {totals['pages']} 页、{totals['words']} 字，原单与拆页子单分别计价"))


def active_role(db, row):
    if not ready(db):
        return None
    project_id = project_id_of(row)
    # 批量导入时同一项目、同一事务只查询一次。持有项目锁的拆页写入会显式失效。
    txn = db.get_transaction()
    if db.info.get('_page_role_txn') is not txn or '_page_roles' not in db.info:
        db.info['_page_role_txn'] = txn
        db.info['_page_roles'] = {}
    roles = db.info['_page_roles']
    if project_id not in roles:
        entries = roles[project_id] = {}
        for record in db.query(TranslationPageSplit).filter_by(project_id=project_id):
            if record.batches:
                entries[record.source_id] = 'source'
                entries.update((UUID(c['id']), 'child') for c in children_of(record))
    return roles[project_id].get(row.id)


def guard_identity(db, row, values):
    keys = ('sub_project_name', 'project_name', 'source_file_name', 'language_pair', 'network_file_path')
    if any(k in values and (values[k] or '') != (getattr(row, k, None) or '') for k in keys):
        if active_role(db, row):
            raise ValueError('文件已按页拆单，请先在“逐页字数”中撤销拆页，再修改文件、路径或翻译方向。')
