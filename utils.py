from search_matching import keyword_like
import datetime
import re
from sqlalchemy.orm import Session
from sqlalchemy import func, text
from models import TranslationProject


INTERNAL_ORDER_NO_PATTERN = re.compile(r"\b(?:TP|IP|AP|HP|DP)-(?:\d{6}|\d{8})-\d{3,}\b")


def normalize_email_subject_order_no(subject: str | None, order_no: str) -> str | None:
    """将新建表单预览中的临时订单号替换为后端最终订单号。"""
    if not subject:
        return subject
    return INTERNAL_ORDER_NO_PATTERN.sub(order_no, subject, count=1)

def generate_order_no(db: Session) -> str:
    """
    生成主订单流水号
    格式: TP-YYMMDD-NNN (如 TP-260304-007)
    """
    # 日期格式改为 YYMMDD (6位)
    from chat_time import now
    today_str = now().strftime("%y%m%d")
    prefix = f"TP-{today_str}-"

    # PostgreSQL 下串行化同一天的主订单号生成；SQLite 等测试数据库无需加锁。
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"translation-order:{today_str}"},
        )

    # 查询今天最大的订单号（匹配新格式，排除子订单）
    last_project = (
        db.query(TranslationProject)
        .filter(keyword_like(TranslationProject.order_no, f"TP-{today_str}-%"))
        .filter(~TranslationProject.order_no.like("%.%"))
        .order_by(TranslationProject.order_no.desc())
        .first()
    )

    if last_project and last_project.order_no:
        try:
            # 提取流水号部分；兼容历史四位流水号。
            seq_str = last_project.order_no.split("-")[-1]
            last_seq = int(seq_str)
            new_seq = last_seq + 1
        except ValueError:
            new_seq = 1
    else:
        new_seq = 1

    from business_numbering import allocate
    return allocate(db, 'translation', prefix, new_seq)


def generate_sub_order_no(db: Session, parent_order_no: str) -> str:
    """
    生成子订单流水号
    格式: TP-YYMMDD-NNN.NNN (如 TP-260304-007.001)

    Args:
        db: 数据库会话
        parent_order_no: 主订单号，如 TP-260304-007
    """
    # 查询该主订单下的最大子订单序号
    sub_pattern = f"{parent_order_no}.%"
    last_sub = (
        db.query(TranslationProject)
        .filter(keyword_like(TranslationProject.order_no, sub_pattern))
        .order_by(TranslationProject.order_no.desc())
        .first()
    )

    if last_sub and last_sub.order_no:
        try:
            # 提取子订单序号 .X 中的 X
            last_seq = int(last_sub.order_no.split(".")[-1])
            new_seq = last_seq + 1
        except ValueError:
            new_seq = 1
    else:
        new_seq = 1

    return f"{parent_order_no}.{new_seq:03d}"
