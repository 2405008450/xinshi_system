"""笔译邮件主题由业务信息生成，不从项目名称或文件名拼接。"""

from datetime import datetime

from business_time import BUSINESS_TIMEZONE
from language_catalog import compact_translation_direction
import re


def strip_translation_manager_contact(subject, contact):
    text = str(subject or '').strip()
    contact = str(contact or '').strip()
    parts = re.split(r'[，,]', text)
    if contact and any(part.strip() == contact for part in parts):
        return '，'.join(part.strip() for part in parts if part.strip() and part.strip() != contact)
    return text


def build_translation_email_subject(source: dict) -> dict:
    deadline = source.get("customer_deadline_time")
    if isinstance(deadline, str):
        try:
            deadline = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
        except ValueError:
            deadline = None
    deadline_text = ""
    if deadline:
        # 现有无时区交稿时间为 UTC+8 本地时间；带偏移值按实际时刻转换。
        deadline = deadline.replace(tzinfo=BUSINESS_TIMEZONE) if deadline.tzinfo is None else deadline.astimezone(BUSINESS_TIMEZONE)
        minute_text = f"{deadline.minute}分" if deadline.minute else ""
        deadline_text = f"{deadline.month}月{deadline.day}日{deadline.hour}点{minute_text}回稿"
    direction = compact_translation_direction(source.get("language_pair"))
    if str(source.get("service_content") or "").strip() == "校对":
        direction = f"{direction}校对"
    fields = [
        ("标题前缀", source.get("subject_prefix")),
        ("订单号", source.get("order_no")),
        ("客户简称", source.get("client_short_name")),
        ("子客户全称", source.get("sub_client_name")),
        ("翻译方向", direction),
        ("客户交稿时间", deadline_text),
    ]
    count = max(0, int(source.get("sub_order_count") or 0))
    if count:
        fields.append(("批次", f"{count}批"))
    parts = [str(value).strip() for _, value in fields if str(value or "").strip()]
    optional = {"标题前缀", "子客户全称", "批次"}
    missing = [label for label, value in fields if label not in optional and not str(value or "").strip()]
    return {"parts": parts, "subject": "，".join(parts), "missing_fields": missing}
