"""将已取消的全职外派状态迁移为项目子类型；默认只预览。"""
import argparse
import json
from pathlib import Path
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, update
from annotation_progress_time import business_now, project_progress_datetime
from pricing_scope_metadata import PricingScopeMetadata
from recruitment_models import RecruitmentProject, RecruitmentProjectProgress


def migrate(conn, *, apply=False, backup_path=None, expected_count=None):
    projects = RecruitmentProject.__table__
    metadata = PricingScopeMetadata.__table__
    query = select(projects.c.id, projects.c.order_no, projects.c.project_status,
                   projects.c.updated_at).where(projects.c.project_status == 'full_time_dispatch')
    rows = conn.execute(query.with_for_update() if apply else query).mappings().all()
    if expected_count is not None and len(rows) not in (0, expected_count):
        raise ValueError('受影响项目数量已变化，请重新核查')
    snapshots = []
    for row in rows:
        existing = conn.execute(select(metadata).where(
            metadata.c.kind == 'recruitment_project', metadata.c.entity_id == row['id']
        ).with_for_update()).mappings().first()
        payload = dict(existing['payload']) if existing else {}
        if payload.get('project_subtype') not in (None, '', '全职外派'):
            raise ValueError(f"{row['order_no']} 已有其他项目子类型，请先核查")
        snapshots.append({'project': dict(row), 'metadata': dict(existing) if existing else None})
    if not apply or not rows:
        return [row['order_no'] for row in rows]
    if backup_path is None:
        raise ValueError('执行前必须指定备份文件')
    Path(backup_path).write_text(json.dumps(snapshots, ensure_ascii=False, default=str, indent=2), encoding='utf-8')
    now = business_now()
    for snapshot in snapshots:
        project = snapshot['project']
        payload = dict(snapshot['metadata']['payload']) if snapshot['metadata'] else {}
        payload['project_subtype'] = '全职外派'
        keys = {'kind': 'recruitment_project', 'entity_id': project['id']}
        if snapshot['metadata']:
            conn.execute(update(metadata).where(metadata.c.kind == keys['kind'],
                         metadata.c.entity_id == keys['entity_id']).values(payload=payload, updated_at=now))
        else:
            conn.execute(metadata.insert().values(**keys, payload=payload, updated_at=now))
        conn.execute(update(projects).where(projects.c.id == project['id']).values(
            project_status='sourcing', updated_at=project_progress_datetime(now)))
        conn.execute(RecruitmentProjectProgress.__table__.insert().values(
            id=uuid4(), project_id=project['id'], from_status='full_time_dispatch', to_status='sourcing',
            note='全职外派由项目状态调整为项目子类型；项目状态调整为立项启动（寻访阶段）',
            is_system=True, occurred_at=project_progress_datetime(now)))
    return [row['order_no'] for row in rows]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--expected-target')
    parser.add_argument('--expected-count', type=int)
    parser.add_argument('--backup')
    args = parser.parse_args()
    from database import engine
    target = f'{engine.url.host}:{engine.url.port}/{engine.url.database}'
    if args.apply and (args.expected_target != target or args.expected_count is None or not args.backup):
        parser.error('执行必须指定匹配的 --expected-target、--expected-count 和 --backup')
    with engine.begin() as conn:
        orders = migrate(conn, apply=args.apply, backup_path=args.backup, expected_count=args.expected_count)
    print(json.dumps({'target': target, 'applied': args.apply, 'count': len(orders), 'orders': orders}, ensure_ascii=False))
