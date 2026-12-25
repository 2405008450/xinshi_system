"""有客户水单的已登记实付，只能以一笔可核实的水单关联，绝不追加实收。"""
from collections import defaultdict
from decimal import Decimal
from uuid import UUID
from pydantic import ValidationError

from payment_proof_comparison import ProofFields, normalize, within_window, transaction_day, proof_name_basis
from receipt_payer import clean


def proof_rows(doc):
    for index, entry in enumerate(doc.get("transactions", [])):
        payer = entry["payer"]
        fields = ProofFields(name=payer["account_name"], amount=payer["amount"] or entry["transaction_amount"],
            currency=(payer["currency"] if payer["amount"] else None) or entry["currency"],
            day=entry["transaction_date"], clock=entry["transaction_time"], timestamp=entry["timestamp"])
        critical = {"payer.account_name", "transaction_date"}
        if not fields.day:
            critical.add("timestamp")
        critical.add("payer.amount" if payer["amount"] else "transaction_amount")
        critical.add("payer.currency" if payer["currency"] and payer["amount"] else "currency")
        if any(f"transactions[{index}].{key}" in entry["review_fields"] for key in critical):
            continue
        item = normalize(fields)
        if any(f"transactions[{index}].{key}" in entry["review_fields"] for key in ("transaction_time","timestamp")):
            item.update(at=None,day=transaction_day(fields.day))
        yield index+1, item


def name_hits(db, row, cache):
    from incoming_bindings import lookup
    from incoming_payments import client_directory, short_name_ids, client_full_name
    from incoming_project_names import project_names
    from icbc_matching import (_owners, contact_clients, masked_name_clients, masked_aliases)
    name = clean(row.get("payer"))
    if not name or "[UNK]" in name or not any(c.isalnum() for c in name):
        return set()
    if "clients" not in cache:
        cache["clients"] = cache[None] if None in cache else client_directory(db)
    directory = cache["clients"]
    bound, warning = lookup(row, cache.get("payer_bindings", {}))
    if warning:
        return set()
    if bound:
        return {str(bound["client"])} if bound["client"] in directory.full_names else set()
    key = ("proof_names", row["account"], name)
    if key not in cache:
        if "*" in name:
            owners = {**masked_name_clients(db,name,cache), **masked_aliases(directory,name,cache)}
        else:
            owners = _owners(db,row,cache)
            owners.update({str(uid):client_full_name(directory,uid,name) for uid in short_name_ids(directory,name)})
        ids = set(owners) | set(contact_clients(db,row,cache))
        for group in project_names(row,directory,owners,cache).values():
            ids.update(group)
        cache[key] = ids
    return cache[key]


def review(reason):
    return dict(reason=reason+"，需人工核对", registration_checked=True, amount_review=True, options=[],
                match_details=["客户水单："+reason, "未关联原付款，未新增实收"])


def prepare(db,cache):
    from payment_proof_store import documents
    if "proof_plans" not in cache:
        plans = [p for p in cache["plans"] if p.get("proof_images")]
        cache["proof_plans"] = plans
        cache["proof_docs"] = documents(db,{UUID(uid) for plan in plans for uid in plan["proof_images"]})
        # 一批流水只整理一次。登记金额有误时仍须找出同日水单，阻止绕过水单重复入账。
        by_amount, by_day = defaultdict(set), defaultdict(set)
        for pos, plan in enumerate(plans):
            by_amount[plan["currency"],Decimal(plan["amount"])].add(pos)
            for image in plan["proof_images"]:
                for _, proof in read_rows(cache,image):
                    if proof["day"]:
                        by_day[proof["day"]].add(pos)
        cache["proof_index"] = by_amount, by_day


def read_rows(cache,image):
    key = ("read",image)
    if key not in cache:
        try:
            cache[key] = list(proof_rows(cache["proof_docs"].get(image,{})))
        except (ValidationError, KeyError, TypeError, ValueError):
            cache[key] = []
    return cache[key]


def inspect_plan(db,row,plan,cache):
    from incoming_payments import unit_matches_client
    from icbc_matching import _matches_account
    from payment_proof_comparison import parsed_stamp
    query = dict(row,payer=row.get("payer") or row.get("ocr_payer_text"))
    from incoming_comparison_dates import lacks_payer_name
    has_name = not lacks_payer_name(row)
    ids = name_hits(db,query,cache) if has_name else set()
    unit = plan["unit"]
    owners = {uid for uid in ids if unit_matches_client(cache["clients"],uid,unit)}
    amount = Decimal(row["amount"])
    code = row.get("currency") or "CNY"
    method = _matches_account(row,plan)
    same_payment = Decimal(plan["amount"])==amount and plan["currency"]==code and method
    relevant = same_payment and (bool(owners) or not ids)
    choices = []
    for image in plan["proof_images"]:
        for number, proof in read_rows(cache,image):
            same_amount = bool(proof["amount"] and Decimal(proof["amount"])==amount)
            same_day = bool(proof["day"] and proof["day"]==transaction_day(row.get("at")))
            same_time = not row.get("date_only") and within_window(row.get("at"),proof["at"])
            gap = None
            if proof["at"] and not row.get("date_only") and (dt:=parsed_stamp(row.get("at"))):
                gap = abs((dt-parsed_stamp(proof["at"])).total_seconds())
            common = False
            if owners or (same_amount and same_time):
                proof_ids = name_hits(db,dict(account=row["account"],payer=proof["name"]),cache)
                common = any(unit_matches_client(cache["clients"],uid,unit) for uid in proof_ids)
            direct = proof_name_basis(query["payer"],proof["name"]) if has_name else None
            if (same_day and same_amount and direct) or (same_time and (
                    (owners and common) or (same_amount and (same_payment or common)))):
                relevant = True
            issues = []
            if not method:
                issues.append("收款账户不一致或未登记")
            if not same_amount:
                issues.append("水单金额不符或缺失")
            if proof["currency"]!=code:
                issues.append("水单币种不符或未明确")
            if not same_time:
                issues.append("日期或时分缺失" if gap is None else "不同日或超过 3 分钟")
            if not owners and not direct:
                issues.append("流水户名未命中登记客户")
            if not common and not direct:
                issues.append("水单户名未命中登记客户")
            matched = same_payment and same_time and same_amount and proof["currency"]==code
            group = "proof_review"
            if matched:
                group = "proof_exact" if owners and common else "proof_direct" if direct else "proof_time"
            if amount<=2000 and amount%100==0:
                issues.append("2000 以内整百，须人工核对")
            item = dict(group=group,name_basis=direct,day=proof["day"],at=proof["at"],gap=gap,number=number,image=image[:8],
                        name=proof["name"],currency=proof["currency"],amount=proof["amount"],issues=issues)
            choices.append(({"proof_exact":0,"proof_direct":1,"proof_time":2,"proof_review":3}[group],
                            gap if gap is not None else float("inf"),image,item))
    if not choices:
        return relevant,None,dict(group="proof_review",issues=["水单尚未读取、无交易或关键字段待复核"])
    _,_,image,item = min(choices,key=lambda choice:choice[:2])
    return relevant,image,item


def payment_evidence(db,row,plan,cache):
    from payment_proof_store import available
    if not plan.get("proof_images"):
        return None
    if "proof_available" not in cache:
        cache["proof_available"] = available(db)
    if not cache["proof_available"]:
        return None
    prepare(db,cache)
    return inspect_plan(db,row,plan,cache)[2]


def proof_match(db,user,row,previous,cache):
    from icbc_matching import _units, payment_plans, _link, registration_signature, COMPANY, PERSONAL
    from incoming_payments import already_booked
    from payment_proof_store import available
    if not row.get("fingerprint") or row.get("account") not in {**COMPANY, **PERSONAL}:
        return None
    if "proof_available" not in cache:
        cache["proof_available"] = available(db)
    if not cache["proof_available"]:
        return None
    if "plans" not in cache:
        cache["plans"] = payment_plans(db,_units(db,user,cache))
    prepare(db,cache)
    plans = cache["proof_plans"]
    if not plans:
        return None
    amount = Decimal(row["amount"])
    code = row.get("currency") or "CNY"
    relevant = False
    matches = {}
    used = {r["registered_link"]["payment_id"] for r in previous if r.get("target") and r.get("registered_link")}
    if "proof_index" in cache:
        by_amount, by_day = cache["proof_index"]
        day = transaction_day(row.get("at"))
        positions = by_amount.get((code,amount),set()) | by_day.get(day,set())
        plans = [plans[n] for n in sorted(positions)]
    for plan in plans:
        related,image,check = inspect_plan(db,row,plan,cache)
        relevant = relevant or related
        if check["group"] in ("proof_exact","proof_direct"):
            key = (plan["unit"]["key"],plan["payment_id"])
            matches[key[0],key[1],image,check["number"]] = plan,check
    if not relevant:
        return None
    if already_booked(row,previous):
        return dict(reason="重复流水，未重复登记",options=[])
    if row.get("date_only") or row.get("manual_input") or row.get("recheck_conflict") or row.get("payer_review"):
        return review("交易时分缺失或原流水需复核")
    if amount<=2000 and amount%100==0:
        return review("2000 元以内（含）的整百金额")
    if not matches:
        return review("未找到户名、实付金额、账户币种一致且与流水同日相差不超过 3 分钟的水单")
    candidates = {(k,p) for k,p,_,_ in matches}
    if len(candidates)!=1:
        return review(f"有 {len(candidates)} 项水单与付款登记符合")
    (_,payment_id,image,number),(plan,check) = next(iter(matches.items()))
    if payment_id in used:
        return review("该付款登记已关联其他流水")
    proof_hits = {(i,n) for _,_,i,n in matches}
    if any(tuple((r.get("registered_link") or {}).get("proof_hit") or ()) in proof_hits
           and r.get("target") for r in previous):
        return review("该笔水单已关联其他流水")
    unit = plan["unit"]
    fields = {k:v for k,v in plan.items() if k!="unit"}
    hit = _link(dict(unit=unit,payment=fields,signature=registration_signature(row,unit,fields)))
    hit["registered_link"]["proof_hit"] = [image,number]
    name_detail = "客户名：流水与水单均命中登记客户"
    if check["group"]=="proof_direct":
        name_detail = f"客户名：水单付款户名与流水对方户名{check['name_basis']}，按水单所在项目关联"
    hit.update(reason="", match_details=[name_detail,
        f"金额：流水、水单与登记实付均为 {code} {amount:.2f}",
        f"日期：同日相差不超过 3 分钟 · 水单 {image[:8]} 第 {number} 笔",
        "已关联原付款登记，未新增实收"])
    return hit
