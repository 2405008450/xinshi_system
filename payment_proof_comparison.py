"""付款凭证与进账流水只读比对，保留原文供复核。"""
from collections import defaultdict
from datetime import datetime
import re
import unicodedata
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from annotation_progress_time import business_datetime
from receipt_amount import amount
from receipt_payer import clean, client_key


PROOF_WINDOW_SECONDS = 5 * 60


class ProofFields(BaseModel):
    model_config = ConfigDict(str_max_length=512, extra="forbid")
    name: str | None
    amount: str | None
    currency: str | None
    day: str | None
    clock: str | None
    timestamp: str | None
    review: bool = False


class Comparison(BaseModel):
    method: str = Field(default="", max_length=120)
    registered_day: str | None = Field(default=None,max_length=10)
    registered_time: str | None = Field(default=None,max_length=8)
    transactions: list[ProofFields] = Field(max_length=100)


_PERIOD = r"[ap]\.?\s*m\.?|上午|下午|凌晨|中午|晚上|早上"


def parsed_stamp(value):
    text = unicodedata.normalize("NFKC", value or "").strip()
    text = re.sub(r"\s*([年月日时分秒:./-])\s*", r"\1", text)
    text = text.translate(str.maketrans({"年":"-", "月":"-", "日":" ", "时":":", "分":":", "秒":""}))
    text = text.rstrip(": ").replace("Z", "+00:00")
    parts = re.fullmatch(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})[T\s]*"
                         rf"({_PERIOD})?\s*(\d{{1,2}}):(\d{{2}})(:\d{{2}}(?:\.\d+)?)?"
                         rf"\s*({_PERIOD})?\s*([+-]\d{{2}}:?\d{{2}})?", text, re.I)
    if not parts:
        return None
    year, month, day, before, hour, mins, seconds, after, zone = parts.groups()
    if before or after:
        if (before and after) or not 1 <= int(hour) <= 12:
            return None
        period = (before or after).lower()
        pm = period.startswith("p") or period in ("下午","中午") or (period=="晚上" and int(hour)!=12)
        hour = str(int(hour) % 12 + (12 if pm else 0))
    try:
        dt = datetime.fromisoformat(f"{year}-{month:0>2}-{day:0>2}T{hour:0>2}:{mins}{seconds or ''}{zone or ''}")
        return business_datetime(dt)
    except ValueError:
        return None


def minute(value):
    dt = parsed_stamp(value)
    return dt.isoformat(timespec="minutes") if dt else None


def transaction_day(value):
    """仅采用明确交易日或转为香港时间的时间戳，不能以记账日期补齐。"""
    stamp = parsed_stamp(value)
    if stamp:
        return stamp.date().isoformat()
    day = clean(value)
    if not re.fullmatch(r"\d{4}[-./年]\d{1,2}[-./月]\d{1,2}日?", day):
        return None
    stamp = parsed_stamp(day + " 00:00")
    return stamp.date().isoformat() if stamp else None


def within_window(left, right):
    a, b = parsed_stamp(left), parsed_stamp(right)
    return bool(a and b and a.date()==b.date() and abs((a-b).total_seconds()) <= PROOF_WINDOW_SECONDS)


def registered_stamp(day, clock):
    """付款表的时间使用 24 小时制，不做水单的上下午双解。"""
    if not day or not clock or not re.fullmatch(r'\d{1,2}:\d{2}(:\d{2})?',clock):
        return None
    return parsed_stamp(f"{day} {clock}")


def normalized_amount(value):
    text = unicodedata.normalize("NFKC", str(value or "")).strip()
    # 付款方账单可能以负号记录支出。仅对比绝对金额，不改变原始符号。
    text = re.sub(r"^[−-]\s*", "", text)
    text = re.sub(r"^([+]?)(?:USD|EUR|HKD|[$€])\s*", r"\1", text, flags=re.I)
    if re.fullmatch(r"\+?\d{1,3}(?:\s\d{3})+(?:\.\d+)?", text):
        text = clean(text)
    return amount(text)


def currency(value):
    code = clean(value).upper()
    return {"人民币":"CNY", "人民币元":"CNY", "RMB":"CNY", "美元":"USD", "美元/汇":"USD",
            "USDOLLARS":"USD", "欧元":"EUR", "欧元/汇":"EUR", "港币":"HKD", "日元":"JPY"}.get(
                code, code if re.fullmatch("[A-Z]{3}", code) else None)


def proof_times(day, clock, timestamp):
    """仅水单允许无时段的 1 至 12 点双解，流水和明确时区的时间保持原义。"""
    raw = " ".join(filter(None, [day, clock]))
    stamp = parsed_stamp(timestamp)
    separate = parsed_stamp(raw) if clock else None
    if stamp and clock:
        separate = parsed_stamp((day or stamp.date().isoformat())+" "+clock)
        if not separate or separate.replace(microsecond=0)!=stamp.replace(microsecond=0):
            return ()
    stamp = stamp or separate or parsed_stamp(day)
    if not stamp or (day and transaction_day(day) not in (None, stamp.date().isoformat())):
        return ()
    source = unicodedata.normalize("NFKC", raw+" "+(timestamp or ""))
    if 1 <= stamp.hour <= 12 and not re.search(rf"{_PERIOD}|Z|[+-]\d{{2}}:?\d{{2}}\s*$",source,re.I):
        return stamp, stamp.replace(hour=(stamp.hour+12)%24)
    return (stamp,)


def normalize(row):
    name = clean(row.name)
    times = proof_times(row.day,row.clock,row.timestamp)
    stamp = times[0] if times else None
    return dict(name=name or None, amount=normalized_amount(row.amount), currency=currency(row.currency),
                at=stamp.isoformat() if stamp else None, review=row.review,
                alternate_at=times[1].isoformat() if len(times)>1 else None,
                day=stamp.date().isoformat() if stamp else transaction_day(row.day))


def proof_name_basis(left, right):
    """两张凭证的可见文字直接比较。档案关系由进账核对另行判断。"""
    from incoming_project_names import compare as score_names, normalized, MIN_SIMILARITY
    from receipt_payer import payer_prefix
    a, b = client_key(left), client_key(right)
    if any(not any(c.isalnum() for c in name) or "[unk]" in name for name in (a,b)):
        return None
    if "*" in a or "*" in b:
        if (len(a)==len(b) and any(x==y and x.isalnum() for x,y in zip(a,b))
                and all(x==y or "*" in (x,y) for x,y in zip(a,b))):
            return "星号位置匹配"
        return None
    if a==b:
        return "户名一致"
    if payer_prefix(a) and payer_prefix(a)==payer_prefix(b):
        return "户名前缀一致"
    score,reason = score_names(a,normalized(a),b,normalized(b))
    if score>=MIN_SIMILARITY:
        return reason
    return None


def compare(item, candidates):
    name = client_key(item["name"])
    hits = []
    for row in candidates:
        other = client_key(row.get("payer") or row.get("ocr_payer_text"))
        masked = "*" in name or "*" in other
        basis = proof_name_basis(name,other)
        if not basis:
            continue
        code = currency(row.get("currency") or "CNY")
        if item["currency"] and code and item["currency"] != code:
            continue
        uncertain = masked or not code or not item["currency"] or not row.get("payer") or item["review"]
        hits.append(dict(account=row["account"], image=str(row.get("image") or "")[:8],
                         number=row.get("transaction_no"), name_basis=basis, review=uncertain))
    if len(hits)>1:
        status = f"符合 {len(hits)} 笔，请人工核实"
    elif hits:
        status = "三项相符（同日相差不超过 5 分钟）" if not hits[0]["review"] else "疑似相符，请核实户名、币种或复核项"
    else:
        status = "未找到户名、金额和同日 5 分钟内均符合的流水，请核对币种和付款方式"
    if hits and Decimal(item["amount"])<=2000 and Decimal(item["amount"])%100==0:
        status += "，2000 以内整百需人工核对"
    return dict(item, status=status, matches=hits)


def proof_accounts(method):
    """指定渠道只查该渠道，通用公司账户名可对应多个渠道。"""
    from finance_payment_screenshots import ACCOUNTS
    from icbc_matching import COMPANY, PERSONAL

    name = clean(method).casefold()
    for group in ACCOUNTS.values():
        for channel, label in group.items():
            if name == clean(label).casefold():
                return {channel}
    return {channel for channel, label in {**COMPANY, **PERSONAL}.items()
            if name in (clean(label).casefold(), clean(label + "（手机版）").casefold())}


def compare_proofs(db, user, payload):
    from hr_access import can_manage_hr
    from incoming_payments import records
    from icbc_matching import COMPANY, PERSONAL
    items = [normalize(row) for row in payload.transactions]
    if not can_manage_hr(db,user):
        return [dict(item, status="已整理，流水比对仅限进账核对人员") for item in items]
    accounts = proof_accounts(payload.method)
    if payload.method.strip() and not accounts:
        return [dict(item, status="该付款方式暂未对应进账账户") for item in items]
    index = defaultdict(list)
    if accounts:
        for row in records(db):
            if (row.get("account") not in accounts or row.get("excluded") or row.get("date_only")
                    or row.get("duplicate_of") or row.get("resolution")=="已取消核对"):
                continue
            stamp = minute(row.get("at"))
            if stamp:
                index[stamp[:10],normalized_amount(row.get("amount"))].append(row)
    registered = registered_stamp(payload.registered_day,payload.registered_time)
    for item in items:
        stamps = [at for at in (item["at"],item["alternate_at"]) if at]
        if registered:
            stamps.append(registered.isoformat())
        if not item["name"] or "[UNK]" in item["name"] or not item["amount"] or not stamps:
            item["status"] = "户名、金额或日期时分不完整，请人工核实"
        elif not accounts:
            item["status"] = "请选择付款方式后比对流水"
        else:
            days = dict.fromkeys(at[:10] for at in stamps)
            candidates = [r for day in days for r in index[day,item["amount"]]
                          if any(within_window(at,r["at"]) for at in stamps)]
            item.update(compare(item,candidates))
            if registered:
                item["status"] += f"。已同时比对登记时间 {registered:%Y-%m-%d %H:%M:%S}"
            if item["alternate_at"]:
                item["status"] += (f"。时间可能存在差异，水单未标明上下午，已比对 "
                                   f"{item['at'][11:19]} 和 {item['alternate_at'][11:19]}")
            for match in item["matches"]:
                match["account"] = {**COMPANY, **PERSONAL}.get(match["account"],match["account"])
    return items
