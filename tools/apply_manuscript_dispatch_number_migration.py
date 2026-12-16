"""显式建立笔译派稿编号表、补录已确认明细及更换其旧 T_ 资源号。默认只读核查。"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from uuid import uuid4

from sqlalchemy import func, inspect, select, text, update
from sqlalchemy.orm import Session, load_only

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from business_numbering import BusinessNumberDeletionHistory as Deletion, BusinessNumberLease as Lease, lock_scope
from business_time import BUSINESS_TIMEZONE, business_iso
from manuscript_dispatch_numbers import ensure_dispatch_numbers, project_day, _historical_time
from manuscript_models import ManuscriptArrangement as Line, ManuscriptDispatch as Batch
from manuscript_models import ManuscriptDispatchNumber as Number
from models import TranslationProject as Project, TranslationSubOrder as Child, Translator
from resource_models import ResourcePerson as Person
from talent_edit_audit import TalentEditLog
from talent_wechat_accounts import lock_account_writes


def apply_migration(connection):
    Number.__table__.create(connection, checkfirst=True)


def _eligible(db):
    stmt = (
        select(Line, Batch.confirmed_at, Batch.translation_project_id, Batch.sub_order_id,
               Project.id, Child.parent_project_id)
        .options(load_only(Line.id, Line.status, Line.translator_id, Line.created_at,
                           Line.reassigned_at, Line.reassigned_from_arrangement_id, Line.dispatch_id,
                           Line.translation_project_id, Line.sub_order_id, Line.order_no_snapshot))
        .outerjoin(Batch, Batch.id == Line.dispatch_id)
        .outerjoin(Project, Project.id == Line.translation_project_id)
        .outerjoin(Child, Child.id == Line.sub_order_id)
        .where(Line.status != "draft",
               (Batch.confirmed_at.is_not(None)) | (Line.status.in_(("ready", "failed", "sent"))) |
               (Line.sent_at.is_not(None)) | (Line.reassigned_at.is_not(None)))
        .order_by(Line.id)
    )
    lines, times = [], {}
    for line, confirmed, parent_id, sub_id, project_id, child_parent in db.execute(stmt):
        if (not project_id or (line.sub_order_id and child_parent != project_id)
                or (line.dispatch_id and (parent_id, sub_id) != (project_id, line.sub_order_id))):
            raise ValueError("原项目或子订单关联异常，已中止")
        project_day(line.order_no_snapshot)
        times[line.id] = _historical_time(line, confirmed)
        lines.append(line)
    return lines, times


def _resources(db, translator_ids):
    if not translator_ids:
        return {}
    records = db.execute(
        select(Translator.id, Person.id, Person.resource_code, Translator.translator_code,
               Person.archived_into_id, Person.updated_at, Translator.updated_at)
        .join(Person, Person.id == Translator.resource_person_id)
        .where(Translator.id.in_(translator_ids)).order_by(Translator.id)
    ).all()
    if len(records) != len(translator_ids):
        raise ValueError("存在未关联人才档案的译员")
    result = {}
    for tid, pid, code, old, archived, updated, translator_updated in records:
        if archived or code != old or not re.fullmatch(r"RC[0-9]{6,}|T_[a-zA-Z0-9_]+", code or ""):
            raise ValueError("资源编号不一致、格式异常或已归档，未改动")
        result[tid] = dict(person_id=pid, code=code, person_updated=updated, translator_updated=translator_updated)
    return result


def inventory(db):
    lines, times = _eligible(db)
    initialized = inspect(db.connection()).has_table(Number.__tablename__)
    existing = {}
    if initialized:
        existing = {row.arrangement_id: row for row in db.scalars(
            select(Number).where(Number.arrangement_id.is_not(None))
        )}
    pending = []
    snapshots = []
    for line in lines:
        previous = existing.get(line.id)
        if previous:
            if ((previous.translator_id, previous.translation_project_id, previous.sub_order_id) !=
                    (line.translator_id, line.translation_project_id, line.sub_order_id)
                    or previous.dispatch_order_no !=
                    f"{previous.resource_code}-TP{previous.project_day:%y%m%d}-{previous.sequence_no:02d}"):
                raise ValueError("原编号关联或格式校验未通过")
            continue
        pending.append(line)
        snapshots.append(dict(id=line.id, translator_id=line.translator_id,
                              project_id=line.translation_project_id, sub_order_id=line.sub_order_id,
                              dispatch_id=line.dispatch_id, old_number=line.order_no_snapshot,
                              status=line.status, assigned_at=business_iso(times[line.id])))
    people = _resources(db, {line.translator_id for line in pending})
    old = {tid: item for tid, item in people.items() if item["code"].startswith("T_")}
    backup = {"lines": snapshots, "resources": [dict(translator_id=tid, **item) for tid, item in people.items()]}
    digest = hashlib.sha256(json.dumps(backup, default=str, sort_keys=True).encode()).hexdigest()
    summary = dict(initialized=initialized, eligible=len(lines), pending=len(pending),
                   numbered=len(lines)-len(pending), legacy_resources=len(old),
                   legacy_lines=sum(line.translator_id in old for line in pending),
                   draft=db.scalar(select(func.count()).select_from(Line).where(Line.status == "draft")),
                   digest=digest)
    return summary, pending, old, backup


def _fresh_codes(db, count):
    # 复用人才总库的生成序列，不占用现有租约、已用号或删除记录中的号码。
    result = []
    while len(result) < count:
        candidates = [f"RC{value:06d}" for value in db.scalars(text(
            "SELECT nextval('resource_person_code_seq') FROM generate_series(1, :amount)"
        ), {"amount": count-len(result)})]
        occupied = set(db.scalars(
            select(Person.resource_code).where(Person.resource_code.in_(candidates)).union_all(
                select(Translator.translator_code).where(Translator.translator_code.in_(candidates)),
                select(Lease.number).where(Lease.scope == "talent", Lease.number.in_(candidates)),
                select(Deletion.number).where(Deletion.scope == "talent", Deletion.number.in_(candidates)),
            )
        ))
        result.extend(code for code in candidates if code not in occupied)
    return result


def replace_legacy_codes(db, old, migration_id):
    if not old:
        return {}
    lock_account_writes(db)
    lock_scope(db, "talent")
    names = dict(db.execute(select(Person.id, Person.full_name).where(
        Person.id.in_([item["person_id"] for item in old.values()])
    ).order_by(Person.id).with_for_update()).all())
    db.execute(select(Translator.id).where(Translator.id.in_(old.keys())).order_by(Translator.id).with_for_update()).all()
    if _resources(db, set(old)) != old:
        raise ValueError("资源档案已变更，请重新核查")
    now = datetime.now(BUSINESS_TIMEZONE)
    local = now.replace(tzinfo=None)
    replacements = dict(zip(old, _fresh_codes(db, len(old)), strict=True))
    for tid, code in replacements.items():
        pid, before = old[tid]["person_id"], old[tid]["code"]
        for model, pk, field in ((Person, pid, Person.resource_code), (Translator, tid, Translator.translator_code)):
            result = db.execute(update(model).where(model.id == pk, field == before)
                                .values({field: code, model.updated_at: local})
                                .execution_options(synchronize_session=False))
            if result.rowcount != 1:
                raise ValueError("资源号更新数量异常")
        db.add(Deletion(id=uuid4(), scope="talent", number=before, entity_type="resource_person",
                        entity_id=str(pid), entity_name=names[pid], actor_name="笔译派稿编号迁移",
                        deleted_at=now, snapshot={"operation": "replace_resource_code",
                        "resource_code": before, "replacement_code": code, "translator_id": str(tid),
                        "migration_id": str(migration_id)}))
        db.add(TalentEditLog(id=uuid4(), person_id=pid, resource_code=code, person_name=names[pid],
                             actor_account="system", actor_name="笔译派稿编号迁移",
                             source="manuscript_dispatch_number", created_at=now,
                             changes={"resource_code": {"before": before, "after": code}}))
    db.flush()
    if {tid: item["code"] for tid, item in _resources(db, set(old)).items()} != replacements:
        raise ValueError("资源主档与译员目录未同步，回滚")
    return replacements


def migrate(db, expected_digest, backup_dir):
    summary, pending, old, backup = inventory(db)
    if expected_digest != summary["digest"]:
        raise ValueError("待改号的明细或资源已变化，请重新预检")
    run_id = uuid4()
    if pending:
        backup_dir.mkdir(parents=True, exist_ok=True)
        path = backup_dir / f"dispatch-{datetime.now(BUSINESS_TIMEZONE):%Y%m%d-%H%M%S%z}-{run_id.hex[:8]}.dump"
        with path.open("x", encoding="utf-8") as stream:
            json.dump(dict(migration_id=str(run_id), **backup), stream, default=str, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
    apply_migration(db.connection())
    replaced = replace_legacy_codes(db, old, run_id)
    created = ensure_dispatch_numbers(db, pending, actor_id=None, assigned_at=None, migration_id=run_id)
    after, _, _, _ = inventory(db)
    if after["pending"] or len(created) != len(pending) or summary["eligible"] != after["numbered"]:
        raise ValueError("派稿编号数量校验失败，回滚")
    return dict(after, inserted=len(created), converted_resources=len(replaced), migration_id=str(run_id))


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-target", required=True)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--apply-digest", help="只允许处理本次只读预检确认过的变更集")
    args = parser.parse_args()
    host = socket.gethostname()
    roots = {"william": Path(r"D:\xinshi_system"), "pc": Path(r"E:\xinshi_system")}
    if roots.get(host.lower()) != ROOT or Path.cwd().resolve() != ROOT:
        raise SystemExit("主机或项目目录不匹配")
    if Path(sys.executable).absolute() != ROOT / ".venv/Scripts/python.exe":
        raise SystemExit("请使用项目虚拟环境")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if commit != args.expected_commit:
        raise SystemExit("Git 提交不匹配")
    from database import engine
    target = f"{engine.url.host}:{engine.url.port}/{engine.url.database}"
    if target != args.confirm_target or target != "43.132.156.72:15432/xinshi_system":
        raise SystemExit("数据库目标不匹配")
    if os.getenv("LOCAL_SCHEMA_MIGRATIONS_ENABLED", "").lower() != "false":
        raise SystemExit("必须关闭启动自动迁移")
    import main  # noqa: F401 仅注册关联模型，不运行启动钩子
    print(f"host={host} root={ROOT} commit={commit} target={target}")
    with Session(engine, autoflush=False) as db, db.begin():
        if not args.apply_digest:
            db.execute(text("SET TRANSACTION READ ONLY"))
        if db.scalar(text("SELECT current_database()")) != engine.url.database:
            raise ValueError("实际数据库不匹配")
        if args.apply_digest:
            db.execute(text("SET LOCAL lock_timeout = '5s'"))
            db.execute(text("SET LOCAL statement_timeout = '30s'"))
            result = migrate(db, args.apply_digest, ROOT / "backups")
        else:
            result = inventory(db)[0]
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    run()
