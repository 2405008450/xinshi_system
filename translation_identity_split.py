"""同一文件中夹带的其他证件按类型拆到下一级，随原单一起提交。"""
from pathlib import PureWindowsPath

from fastapi import HTTPException

from translation_certificates import AUTO_SPLIT_CATEGORIES, identity_groups
from translation_page_certificates import is_certificate_client
from translation_page_service import PageOperation, blocked, conflict, file_name, number_of, split
from translation_page_split import ready
from word_count_service import attach_entity_matrices


def requested(certificate):
    return bool(certificate and certificate.category in AUTO_SPLIT_CATEGORIES and certificate.identity_split)


def _job_file(jobs, actor, certificate, owner):
    from document_word_count_jobs import status
    reference = certificate.identity_split
    if reference.job_id not in jobs:
        jobs[reference.job_id] = status(actor, reference.job_id)
    job = jobs[reference.job_id]
    if not job or job['status'] != 'completed' or reference.file_index >= len(job['files']):
        conflict('证件逐页统计已失效，请重新提取后再保存')
    result = job['files'][reference.file_index]
    name = PureWindowsPath(result['name'])
    if name.name.casefold() != file_name(owner).strip().casefold():
        conflict('证件统计对应的文件名已变化，请重新提取')
    # 不同子目录可能有同名原件。不能让其中一个文件的页码落到另一个订单上。
    if len(name.parts) > 1 and owner.network_file_path and owner.network_file_path != '同上一级订单':
        path = PureWindowsPath(owner.network_file_path)
        if path.name.casefold() == name.name.casefold() and PureWindowsPath(*path.parts[-len(name.parts):]) != name:
            conflict('证件统计对应的原文目录已变化，请重新提取')
    groups = identity_groups(result['name'], result.get('page_counts') or [])
    if not groups or groups != result.get('identity_groups') or (result.get('certificate') or {}).get('category') != certificate.category:
        conflict('证件分组与本次提取的类型或页码不一致，请重新提取后核对')
    return result, groups


def apply_splits(db, root, candidates, actor):
    """调用方持有母单锁。只消费本人统计任务，页码、类别、各页计量不采信前端。"""
    pending = [(owner, cert) for owner, cert in candidates if requested(cert)]
    if not pending:
        return []
    from translation_direction_service import preserves_order_statistics, stored_directions
    from translation_page_split_finance import check_page_split_finance
    if not actor:
        raise HTTPException(403, '无法核实工作量提取人，请重新登录')
    db.flush()
    if not ready(db):
        raise HTTPException(503, '逐页拆单表尚未初始化')
    if not is_certificate_client(db, root):
        conflict('该订单客户不适用证件自动拆分，请重新核对客户')
    orders = attach_entity_matrices(db, [root])
    jobs, created = {}, []
    for source, cert in pending:
        result, groups = _job_file(jobs, actor, cert, source)
        targets = [source]
        if len(stored_directions(source.language_pair)) > 1:
            direct = [row for row in orders.values() if row is not root
                      and row.sub_order_no.rsplit('.', 1)[0] == number_of(source)]
            if preserves_order_statistics(source, direct, parse_directions=stored_directions):
                targets = direct
        for owner in targets:
            if (getattr(owner, 'page_split', None) or {}).get('role') in ('child', 'source'):
                conflict('该文件已拆页，不能重复生成子订单，请刷新后核对')
            reason = blocked(owner, orders, None, automatic=True)
            if reason:
                conflict(f'{number_of(owner)}：{reason}')
            check_page_split_finance(db, root, owner)
            owner._page_certificate_client = True
            operation = PageOperation(revision='initial', groups=groups)
            created.extend(split(db, root, orders, owner, None, operation, actor, result=result,
                                 confirmation=cert if cert.review_confirmed else None))
    db.flush()
    db.info.pop('_page_roles', None)
    db.expire(root, ['sub_orders'])
    return created


def apply_initial(db, root, certificate, details, actor):
    by_number = {f'{root.order_no}.{suffix}': row.certificate for suffix, row in details.items()
                 if requested(row.certificate)}
    candidates = [(root, certificate)]
    if by_number:
        db.flush()
        db.expire(root, ['sub_orders'])
        children = {row.sub_order_no: row for row in root.sub_orders}
        if not by_number.keys() <= children.keys():
            conflict('待拆分证件与本次生成的子订单不一致，请核对后重试')
        candidates.extend((children[number], cert) for number, cert in by_number.items())
    return len(apply_splits(db, root, candidates, actor))
